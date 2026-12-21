import AppKit
import ApplicationServices

// One stable optional Accessibility identity for all posts. No message content,
// destination names, history, account API, or global event/clipboard listeners.
private let telegram = "ru.keepcoder.Telegram"
private let telegramType = NSPasteboard.PasteboardType("TelegramTextPboardType")
private let russian = Locale.preferredLanguages.first?.hasPrefix("ru") == true
private func localized(_ en: String, _ ru: String) -> String { russian ? ru : en }
private let manual = localized("Choose a chat and paste with ⌘V", "Выбери чат и нажми ⌘V")
private let noChange = localized("Draft untouched. Paste with ⌘V if needed.", "Черновик без изменений. Для вставки нажми ⌘V.")

private enum Step { case awaitingSearch, choosing, finished }
private enum Result: Equatable { case wait, paste, manual, stop }

private struct Picker {
    var step: Step = .awaitingSearch
    mutating func update(active: Bool, intact: Bool, search: Bool, editor: Bool,
                         newEditor: Bool, empty: Bool, timedOut: Bool) -> Result {
        guard step != .finished else { return .stop }
        guard active && intact else { step = .finished; return .stop }
        if timedOut { step = .finished; return search ? .stop : .manual }
        if search { step = .choosing; return .wait }
        guard step == .choosing, editor else { return .wait }
        step = .finished
        return newEditor && empty ? .paste : .manual
    }
}

private func ax(_ item: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(item, key as CFString, &result) == .success else { return nil }
    return result
}
private func element(_ item: AXUIElement, _ key: String) -> AXUIElement? {
    guard let value = ax(item, key), CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}
private func role(_ item: AXUIElement) -> String? { ax(item, kAXRoleAttribute) as? String }
private func empty(_ field: AXUIElement) -> Bool {
    (ax(field, kAXNumberOfCharactersAttribute) as? NSNumber)?.intValue == 0
}

// The chat list can have focus when Telegram opens. Record existing editors
// by identity only so dismissing the picker cannot paste into an old chat.
private func priorEditors(_ window: AXUIElement, focus: AXUIElement) -> [AXUIElement]? {
    if role(focus) == kAXTextAreaRole { return [focus] }
    var visited = 0
    var editors: [AXUIElement] = []
    var pending = [window]
    while let item = pending.popLast() {
        visited += 1
        guard visited <= 750, let kind = role(item) else { return nil }
        if kind == kAXTextAreaRole { editors.append(item); continue }
        // Exclude rows and non-editable leaves. Never request visible text or values.
        if [kAXButtonRole, kAXStaticTextRole, kAXImageRole, kAXRowRole, kAXTextFieldRole,
            kAXMenuBarRole, "AXLink", kAXScrollBarRole].contains(kind) { continue }
        if let children = ax(item, kAXChildrenAttribute) as? [AXUIElement] {
            pending.append(contentsOf:children)
        }
    }
    return editors
}

private func requestAccess() {
    let prompt = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
    _ = AXIsProcessTrustedWithOptions([prompt: true] as CFDictionary)
}

// Use the target app's own menu items. Never generate keystrokes or press Return.
private func invoke(_ letter: String, on app: AXUIElement, target: NSRunningApplication,
                    ready: () -> Bool) -> Bool {
    guard letter == "K" || letter == "V", let bar = element(app, kAXMenuBarAttribute) else { return false }
    func children(_ item: AXUIElement) -> [AXUIElement] {
        (ax(item, kAXChildrenAttribute) as? [AXUIElement]) ?? []
    }
    for top in children(bar).dropFirst() {
        guard let menu = children(top).first, role(menu) == kAXMenuRole else { continue }
        for item in children(menu) {
            let key = (ax(item, kAXMenuItemCmdCharAttribute) as? String)?.uppercased()
            let virtual = (ax(item, kAXMenuItemCmdVirtualKeyAttribute) as? NSNumber)?.intValue
            guard key == letter || ((key ?? "").isEmpty && virtual == (letter == "K" ? 40 : 9)),
                  (ax(item, kAXMenuItemCmdModifiersAttribute) as? NSNumber)?.intValue == 0,
                  (ax(item, kAXEnabledAttribute) as? Bool) == true else { continue }
            guard target.bundleIdentifier == telegram, target.isActive, ready() else { return false }
            return AXUIElementPerformAction(item, kAXPressAction as CFString) == .success
        }
    }
    return false
}

private final class Draft: NSObject, NSApplicationDelegate {
    let revision: Int
    var panel: NSPanel?
    var target: NSRunningApplication?
    var timer: Timer?
    var expiry: Timer?
    var inSettings = false

    init(revision: Int) { self.revision = revision }
    var ready: Bool {
        let board = NSPasteboard.general
        guard board.changeCount == revision, let types = board.types else { return false }
        return types.contains(telegramType) && !types.contains(.string) && !types.contains(.rtf)
            && !types.contains(.html) && board.changeCount == revision
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard ready, let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: telegram),
              Bundle(url: url)?.bundleIdentifier == telegram else { finish(); return }
        let config = NSWorkspace.OpenConfiguration()
        config.activates = true
        NSWorkspace.shared.openApplication(at: url, configuration: config) { app, _ in
            DispatchQueue.main.async {
                guard let app, app.bundleIdentifier == telegram else { self.finish(); return }
                self.target = app
                app.activate(options: [])
                self.start(attempts: 25)
            }
        }
    }

    func start(attempts: Int) {
        guard let target, ready else { finish(); return }
        guard target.isActive else {
            guard attempts > 0 else { finish(); return }
            DispatchQueue.main.asyncAfter(deadline: .now()+0.1) { self.start(attempts: attempts-1) }
            return
        }
        guard AXIsProcessTrusted() else {
            hint(manual, configure: true)
            return
        }
        let app = AXUIElementCreateApplication(target.processIdentifier)
        AXUIElementSetMessagingTimeout(app, 0.4)
        guard let window = element(app, kAXFocusedWindowAttribute),
              let initial = element(app, kAXFocusedUIElementAttribute) else {
            guard attempts > 0 else { hint(manual); return }
            DispatchQueue.main.asyncAfter(deadline: .now()+0.1) { self.start(attempts: attempts-1) }
            return
        }
        let existing = priorEditors(window, focus: initial)
        guard invoke("K", on: app, target: target, ready: { self.ready }) else {
            hint(manual)
            return
        }
        // Only a new empty composer after the switcher's search field is eligible.
        // On Escape the original editor is restored. Never modify that draft.
        let deadline = ProcessInfo.processInfo.systemUptime + 45
        var state = Picker()
        var sawSearch = false
        let openingDeadline = ProcessInfo.processInfo.systemUptime + 2.5
        timer = Timer.scheduledTimer(withTimeInterval: 0.12, repeats: true) { [weak self] timer in
            guard let self, target.isActive,
                  let current = element(app, kAXFocusedWindowAttribute), CFEqual(current, window) else {
                timer.invalidate()
                self?.finish()
                return
            }
            let now = ProcessInfo.processInfo.systemUptime
            let focus = element(app, kAXFocusedUIElementAttribute)
            let kind = focus.flatMap(role)
            let search = kind == kAXTextFieldRole && focus.map { !CFEqual($0, initial) } == true
            sawSearch = sawSearch || search
            let editor = kind == kAXTextAreaRole
            let changed = editor && focus.map { candidate in
                existing?.contains(where: { CFEqual(candidate, $0) }) == false
            } == true
            let result = state.update(active: target.isActive, intact: !editor || !sawSearch || self.ready, search: search,
                editor: editor, newEditor: changed, empty: editor && focus.map(empty) == true,
                timedOut: now > deadline || (!sawSearch && now > openingDeadline))
            if result == .wait { return }
            timer.invalidate()
            if result == .stop { self.finish(); return }
            guard result == .paste, let focus else { self.hint(noChange); return }
            let pasted = invoke("V", on: app, target: target) {
                guard let check = element(app, kAXFocusedUIElementAttribute),
                      CFEqual(check, focus), empty(check), let active = element(app, kAXFocusedWindowAttribute),
                      CFEqual(active, window) else { return false }
                return self.ready
            }
            if pasted { self.finish() } else { self.hint(noChange) }
        }
    }

    func makePanel(_ message: String, configure: Bool) -> NSPanel {
        let panel = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        panel.isReleasedWhenClosed = false
        panel.hidesOnDeactivate = false
        panel.level = .floating
        panel.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
        panel.backgroundColor = .clear
        panel.isOpaque = false
        panel.hasShadow = true
        let backdrop = NSVisualEffectView()
        backdrop.material = .popover
        backdrop.state = .active
        backdrop.wantsLayer = true
        backdrop.layer?.cornerRadius = 16
        backdrop.layer?.masksToBounds = true
        panel.contentView = backdrop
        let stack = NSStackView()
        stack.orientation = .horizontal
        stack.spacing = 12
        let icon = NSImageView(image: NSImage(systemSymbolName:"paperplane.fill", accessibilityDescription:nil)!)
        icon.contentTintColor = .systemBlue
        let label = NSTextField(labelWithString: message)
        label.font = .systemFont(ofSize: 13, weight: .medium)
        stack.addArrangedSubview(icon)
        stack.addArrangedSubview(label)
        if configure {
            let setup = NSButton(title: localized("Auto-paste…", "Автовставка…"),
                                target: self, action: #selector(settings))
            setup.bezelStyle = .rounded
            stack.addArrangedSubview(setup)
        }
        let close = NSButton(image: NSImage(systemSymbolName:"xmark.circle.fill", accessibilityDescription:"Close")!,
                             target: self, action: #selector(finish))
        close.isBordered = false
        close.contentTintColor = .secondaryLabelColor
        stack.addArrangedSubview(close)
        backdrop.addSubview(stack)
        let size = stack.fittingSize
        let screen = (NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.main)!
        let area = screen.visibleFrame
        panel.setFrame(NSRect(x:area.midX - size.width/2 - 16, y:area.maxY - 79,
                              width:size.width + 32, height:50), display:false)
        stack.frame = NSRect(x:16, y:(50-size.height)/2, width:size.width, height:size.height)
        return panel
    }

    func hint(_ message: String, configure: Bool = false) {
        guard let target, target.isActive, ready else { finish(); return }
        let panel = makePanel(message, configure:configure)
        panel.orderFrontRegardless()
        self.panel = panel
        expiry = Timer.scheduledTimer(withTimeInterval: configure ? 9 : 5, repeats:false) { [weak self] _ in
            self?.finish()
        }
        NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(switched),
            name: NSWorkspace.didActivateApplicationNotification, object: nil)
    }

    @objc func switched() {
        if !inSettings && target?.isActive != true { finish() }
    }

    @objc func settings() {
        inSettings = true
        expiry?.invalidate()
        panel?.orderOut(nil)
        let dialog = NSAlert()
        dialog.messageText = localized("Enable automatic paste in Telegram?", "Включить автовставку в Telegram?")
        dialog.informativeText = localized(
            "Allow Telegram Draft in Privacy & Security → Accessibility. On the next Send, it can open the chat picker and paste into a new empty chat. You review and send in Telegram.",
            "Разреши Telegram Draft в разделе «Конфиденциальность и безопасность» → «Универсальный доступ». При следующем нажатии Send откроется выбор чата. Пост вставится в новое пустое поле. Отправку подтверждаешь ты в Telegram.")
        dialog.addButton(withTitle: localized("Continue", "Продолжить"))
        dialog.addButton(withTitle: localized("Cancel", "Отмена")).keyEquivalent = "\u{1b}"
        NSApp.activate(ignoringOtherApps: true)
        if dialog.runModal() == .alertFirstButtonReturn {
            requestAccess()
        }
        finish()
    }

    @objc func finish() {
        timer?.invalidate()
        expiry?.invalidate()
        panel?.orderOut(nil)
        NSApp.terminate(nil)
    }
}

private func policyTest() {
    var picker = Picker()
    func tick(search: Bool = false, editor: Bool = false, changed: Bool = false, blank: Bool = true,
              active: Bool = true, intact: Bool = true, late: Bool = false) -> Result {
        picker.update(active: active, intact: intact, search: search, editor: editor,
                      newEditor: changed, empty: blank, timedOut: late)
    }
    precondition(tick(editor: true, changed: true) == .wait)
    precondition(tick(search: true) == .wait)
    precondition(tick(editor: true, changed: true) == .paste)
    precondition(tick(editor: true, changed: true) == .stop)
    for reason in 0..<5 {
        picker = Picker()
        precondition(tick(search: true) == .wait)
        let blocked = tick(editor:true, changed:reason != 0, blank:reason != 1, active:reason != 2,
                           intact:reason != 3, late:reason == 4)
        precondition(blocked == .stop || blocked == .manual)
        precondition(tick(editor:true, changed:true) == .stop)
    }
    print("Picker safeguards passed")
}

if CommandLine.arguments.contains("--access-status") {
    print(AXIsProcessTrusted() ? "allowed" : "not-authorized")
} else if CommandLine.arguments.contains("--setup") {
    // Only the system can grant this permission, under the user's control.
    _ = NSApplication.shared
    requestAccess()
    RunLoop.current.run(until: Date().addingTimeInterval(0.6))
} else if CommandLine.arguments.contains("--test-policy") {
    policyTest()
} else if CommandLine.arguments.contains("--test-panel") {
    _ = NSApplication.shared
    let delegate = Draft(revision: -1)
    for setup in [true, false] {
        let panel = delegate.makePanel(setup ? manual : noChange, configure: setup)
        guard let row = panel.contentView?.subviews.first as? NSStackView,
              row.arrangedSubviews.count == (setup ? 4 : 3),
              row.frame.width > 145, row.frame.height > 0, row.frame.height <= 50,
              NSContainsRect(panel.contentView!.bounds, row.frame),
              !panel.isVisible else { exit(1) }
        print("Panel", Int(row.frame.width), Int(row.frame.height), "setup", setup)
        panel.close()
    }
} else if CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--draft",
          let revision = Int(CommandLine.arguments[2]) {
    let application = NSApplication.shared
    let delegate = Draft(revision: revision)
    application.setActivationPolicy(.accessory)
    application.delegate = delegate
    application.run()
} else { exit(2) }
