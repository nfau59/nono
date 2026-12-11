// NONO for macOS: a native window around the local NONO server.
// It reuses a NONO that is already running, otherwise starts the bundled one and stops it on quit.
import Cocoa
import WebKit

let defaultPort = 8130

final class AppDelegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var server: Process?
    var port = defaultPort

    var sigterm: DispatchSourceSignal?

    func applicationDidFinishLaunching(_ notification: Notification) {
        signal(SIGTERM, SIG_IGN)
        sigterm = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        sigterm?.setEventHandler { NSApp.terminate(nil) }
        sigterm?.resume()
        buildMenu()
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1180, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "NONO"
        window.minSize = NSSize(width: 420, height: 520)
        window.center()
        window.setFrameAutosaveName("NONOMain")
        web = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        web.uiDelegate = self
        web.navigationDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        window.contentView = web
        web.loadHTMLString(Self.splash(""), baseURL: nil)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.global(qos: .userInitiated).async { self.start() }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        if let s = server, s.isRunning { s.terminate() }
    }

    // MARK: server

    func start() {
        if healthy(defaultPort) { return open(defaultPort) }
        let shellPath = loginPath()
        guard let python = findPython(path: shellPath) else {
            return fail("NONO needs Python 3.9 or newer.<br><a href=\"https://www.python.org/downloads/\">python.org/downloads</a>")
        }
        let resources = Bundle.main.resourcePath!
        let portFile = NSTemporaryDirectory() + "nono-port-\(getpid())"
        try? FileManager.default.removeItem(atPath: portFile)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: python)
        p.arguments = ["-m", "nono", "serve", "--port", String(defaultPort), "--no-browser", "--port-file", portFile]
        var env = ProcessInfo.processInfo.environment
        env["PYTHONPATH"] = resources
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PATH"] = shellPath  // so installed agents (claude, codex…) are found
        env["NONO_PARENT_PID"] = String(getpid())  // the server exits if this app dies
        p.environment = env
        p.standardOutput = FileHandle.nullDevice
        let err = Pipe()
        p.standardError = err
        do { try p.run() } catch { return fail("Could not start NONO: \(error.localizedDescription)") }
        server = p
        for _ in 0..<150 {
            if !p.isRunning {
                let msg = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
                return fail("NONO stopped.<pre>\(msg.suffix(800))</pre>")
            }
            if let s = try? String(contentsOfFile: portFile, encoding: .utf8), let n = Int(s.trimmingCharacters(in: .whitespacesAndNewlines)), healthy(n) {
                return open(n)
            }
            Thread.sleep(forTimeInterval: 0.1)
        }
        fail("NONO did not start in time.")
    }

    func open(_ n: Int) {
        port = n
        DispatchQueue.main.async { self.web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(n)/")!)) }
    }

    func fail(_ html: String) {
        DispatchQueue.main.async { self.web.loadHTMLString(Self.splash(html), baseURL: nil) }
    }

    func healthy(_ n: Int) -> Bool {
        guard let url = URL(string: "http://127.0.0.1:\(n)/api/health") else { return false }
        var ok = false
        let sem = DispatchSemaphore(value: 0)
        var req = URLRequest(url: url)
        req.timeoutInterval = 0.8
        URLSession.shared.dataTask(with: req) { data, resp, _ in
            if let r = resp as? HTTPURLResponse, r.statusCode == 200, let d = data, String(decoding: d, as: UTF8.self).contains("\"ok\"") { ok = true }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + 1.2)
        return ok
    }

    func run(_ exe: String, _ args: [String], path: String? = nil) -> String? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: exe)
        p.arguments = args
        if let path = path { p.environment = ["PATH": path, "HOME": NSHomeDirectory()] }
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { return nil }
        p.waitUntilExit()
        guard p.terminationStatus == 0 else { return nil }
        return String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    // Apps launched from Finder get a minimal PATH; ask the user's login shell for the real one.
    func loginPath() -> String {
        let shell = ProcessInfo.processInfo.environment["SHELL"] ?? "/bin/zsh"
        let fallback = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:\(NSHomeDirectory())/.local/bin"
        guard let p = run(shell, ["-lc", "echo $PATH"]), !p.isEmpty else { return fallback }
        return p.split(separator: "\n").last.map(String.init).map { $0 + ":" + fallback } ?? fallback
    }

    func findPython(path: String) -> String? {
        var candidates: [String] = []
        if let p = run("/usr/bin/env", ["which", "python3"], path: path) { candidates.append(p) }
        candidates += ["/opt/homebrew/bin/python3", "/usr/local/bin/python3",
                       "/Library/Frameworks/Python.framework/Versions/Current/bin/python3"]
        // /usr/bin/python3 is only a stub until the Command Line Tools are installed.
        if FileManager.default.fileExists(atPath: "/Library/Developer/CommandLineTools/usr/bin/python3") || run("/usr/bin/xcode-select", ["-p"]) != nil {
            candidates.append("/usr/bin/python3")
        }
        for c in candidates where FileManager.default.isExecutableFile(atPath: c) {
            if run(c, ["-c", "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"]) != nil { return c }
        }
        return nil
    }

    // MARK: web view

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = action.request.url, let host = url.host, host != "127.0.0.1" && host != "localhost", url.scheme?.hasPrefix("http") == true {
            NSWorkspace.shared.open(url)
            return decisionHandler(.cancel)
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { NSWorkspace.shared.open(url) }
        return nil
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }

    // MARK: menu

    func buildMenu() {
        let main = NSMenu()
        func add(_ title: String, _ items: [NSMenuItem]) {
            let item = NSMenuItem()
            let menu = NSMenu(title: title)
            items.forEach(menu.addItem)
            item.submenu = menu
            main.addItem(item)
        }
        func item(_ title: String, _ action: Selector?, _ key: String, _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = mods
            return i
        }
        add("NONO", [item("About NONO", #selector(NSApplication.orderFrontStandardAboutPanel(_:)), ""), .separator(),
                     item("Hide NONO", #selector(NSApplication.hide(_:)), "h"), .separator(),
                     item("Quit NONO", #selector(NSApplication.terminate(_:)), "q")])
        add("Edit", [item("Undo", Selector(("undo:")), "z"), item("Redo", Selector(("redo:")), "z", [.command, .shift]), .separator(),
                     item("Cut", #selector(NSText.cut(_:)), "x"), item("Copy", #selector(NSText.copy(_:)), "c"),
                     item("Paste", #selector(NSText.paste(_:)), "v"), item("Select All", #selector(NSText.selectAll(_:)), "a")])
        add("View", [item("Reload", #selector(reload), "r"), item("Open in Browser", #selector(openInBrowser), "o", [.command, .shift])])
        add("Window", [item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"), item("Close", #selector(NSWindow.performClose(_:)), "w")])
        NSApp.mainMenu = main
    }

    @objc func reload() { web.reload() }
    @objc func openInBrowser() { NSWorkspace.shared.open(URL(string: "http://127.0.0.1:\(port)/")!) }

    static func splash(_ message: String) -> String {
        """
        <html><head><meta charset="utf-8"><style>
        html,body{height:100%;margin:0;font:15px -apple-system,system-ui;display:grid;place-items:center;text-align:center;
        background:#f7f6f3;color:#1b1b1f}@media(prefers-color-scheme:dark){html,body{background:#111113;color:#ececf0}}
        .dot{width:10px;height:10px;border-radius:50%;background:#5b4cf0;display:inline-block;margin:0 4px;animation:b 1s infinite alternate}
        .dot:nth-child(2){animation-delay:.2s}.dot:nth-child(3){animation-delay:.4s}@keyframes b{to{opacity:.2;transform:translateY(-4px)}}
        a{color:#5b4cf0}pre{text-align:left;font-size:12px;max-width:80vw;white-space:pre-wrap}
        </style></head><body><div>\(message.isEmpty ? "<span class=dot></span><span class=dot></span><span class=dot></span>" : message)</div></body></html>
        """
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
