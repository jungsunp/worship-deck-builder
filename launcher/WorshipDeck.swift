// Worship Deck.app — a native window around the local review server (#273).
// Starts the server via scripts/launch.sh, shows the review UI in a WKWebView, has its own Dock
// icon and menu, and stops the server when the app quits. Built on the user's Mac by
// scripts/make_app.sh (swiftc ships with the Xcode Command Line Tools); no signing needed.
import Cocoa
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var root = ""
    var base = "http://127.0.0.1:8787"
    var relaunching = false

    func applicationDidFinishLaunching(_ n: Notification) {
        root = (Bundle.main.object(forInfoDictionaryKey: "WorshipDeckRoot") as? String) ?? ""
        buildMenu()
        let cfg = WKWebViewConfiguration()
        web = WKWebView(frame: .zero, configuration: cfg)
        web.uiDelegate = self; web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Worship Deck"
        window.contentView = web
        // A floor so tiling (⌃⌥← twice) can't shrink it to a 2-pt sliver that then gets saved and
        // restored on every launch; a saved frame that is too small or off every screen is dropped.
        window.minSize = NSSize(width: 800, height: 500)
        window.setFrameAutosaveName("WorshipDeckMain")
        let restored = window.setFrameUsingName("WorshipDeckMain")
        let f = window.frame
        if !restored || f.width < window.minSize.width || f.height < window.minSize.height
            || !NSScreen.screens.contains(where: { $0.visibleFrame.intersects(f) }) {
            window.setContentSize(NSSize(width: 1280, height: 820)); window.center()
        }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        web.loadHTMLString("<body style='font:16px -apple-system;color:#888;padding:3em'>Worship Deck 시작 중…</body>", baseURL: nil)

        let exe = Bundle.main.executablePath ?? ""
        let builtAt = modified(exe)
        DispatchQueue.global().async {
            let out = self.run("\(self.root)/scripts/launch.sh", ["--no-open", "--print-url"])
            DispatchQueue.main.async {
                // The update inside launch.sh rebuilt this app: reopen as the new build now, so a
                // launcher fix needs one restart, not two. The server it just started stays up.
                if let at = builtAt, let now = self.modified(exe), now != at {
                    self.relaunching = true
                    let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/bin/open")
                    p.arguments = ["-n", Bundle.main.bundlePath]
                    if (try? p.run()) != nil { NSApp.terminate(nil); return }
                    self.relaunching = false
                }
                if let url = out.last.flatMap({ URL(string: $0.trimmingCharacters(in: .whitespacesAndNewlines)) }),
                   url.scheme == "http" {
                    self.base = url.absoluteString
                    self.web.load(URLRequest(url: url))
                } else {
                    let msg = out.joined(separator: "<br>")
                    self.web.loadHTMLString("<body style='font:16px -apple-system;padding:3em'><h2>시작하지 못했습니다</h2>\(msg)<p>설치 프로그램을 다시 실행하거나 logs/server.log 를 확인하세요.</p></body>", baseURL: nil)
                }
            }
        }
    }

    func run(_ path: String, _ args: [String]) -> [String] {
        let p = Process(); p.executableURL = URL(fileURLWithPath: path); p.arguments = args
        let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe
        do { try p.run() } catch { return ["\(error)"] }
        let data = pipe.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
        return (String(data: data, encoding: .utf8) ?? "").split(separator: "\n").map(String.init)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ n: Notification) {
        if !relaunching { _ = run("\(root)/scripts/launch.sh", ["--stop"]) }
    }
    func modified(_ path: String) -> Date? {
        (try? FileManager.default.attributesOfItem(atPath: path))?[.modificationDate] as? Date
    }
    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows f: Bool) -> Bool {
        window.makeKeyAndOrderFront(nil); return true
    }

    @objc func openInBrowser() { if let u = web.url ?? URL(string: base) { NSWorkspace.shared.open(u) } }
    @objc func reload() { web.reload() }

    func buildMenu() {
        let main = NSMenu(); NSApp.mainMenu = main
        @discardableResult
        func add(_ title: String, _ items: [(String, Selector?, String)]) -> NSMenu {
            let item = NSMenuItem(title: title, action: nil, keyEquivalent: ""); main.addItem(item)
            let m = NSMenu(title: title); item.submenu = m
            for (t, sel, key) in items {
                if t == "-" { m.addItem(.separator()); continue }
                m.addItem(NSMenuItem(title: t, action: sel, keyEquivalent: key))
            }
            return m
        }
        add("Worship Deck", [("Open in Browser", #selector(openInBrowser), ""), ("-", nil, ""),
                             ("Quit Worship Deck", #selector(NSApplication.terminate(_:)), "q")])
        add("Edit", [("Undo", Selector(("undo:")), "z"), ("Redo", Selector(("redo:")), "Z"), ("-", nil, ""),
                     ("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"),
                     ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")])
        add("View", [("Reload", #selector(reload), "r")])
        // Registered as the windows menu so macOS adds its own Move & Resize items (tiling, and any
        // shortcut the user bound to them in System Settings, e.g. ⌃⌥← / ⌃⌥→).
        NSApp.windowsMenu = add("Window", [("Minimize", #selector(NSWindow.miniaturize(_:)), "m"),
                                           ("Zoom", #selector(NSWindow.performZoom(_:)), ""),
                                           ("Close", #selector(NSWindow.performClose(_:)), "w")])
    }

    // target=_blank links (e.g. the PDF preview) open in the default browser.
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction,
                 windowFeatures f: WKWindowFeatures) -> WKWebView? {
        if let u = a.request.url { NSWorkspace.shared.open(u) }
        return nil
    }
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame fr: WKFrameInfo,
                 completionHandler ch: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel(); panel.allowsMultipleSelection = p.allowsMultipleSelection
        panel.canChooseDirectories = p.allowsDirectories
        panel.beginSheetModal(for: window) { r in ch(r == .OK ? panel.urls : nil) }
    }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo,
                 completionHandler ch: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = m; a.beginSheetModal(for: window) { _ in ch() }
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo,
                 completionHandler ch: @escaping (Bool) -> Void) {
        let a = NSAlert(); a.messageText = m
        a.addButton(withTitle: "확인"); a.addButton(withTitle: "취소")
        a.beginSheetModal(for: window) { r in ch(r == .alertFirstButtonReturn) }
    }
    // Links to anything but our own server open in the browser, not inside the app window.
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let u = a.request.url, u.scheme?.hasPrefix("http") == true, u.host != "127.0.0.1", a.navigationType == .linkActivated {
            NSWorkspace.shared.open(u); decisionHandler(.cancel)
        } else { decisionHandler(.allow) }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
