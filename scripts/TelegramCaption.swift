import AppKit
import ApplicationServices
import CryptoKit

// Runs only for an explicitly pasted photo. No global keyboard, clipboard or
// chat listeners. Only Telegram's Paste menu item can be invoked.
private let telegram = "ru.keepcoder.Telegram"
private let captionType = NSPasteboard.PasteboardType("TelegramTextPboardType")
private let stamp = NSPasteboard.PasteboardType("local.telegramcopy.photo")
private let labels: Set<String> = [
    "добавить подпись", "подпись", "add a caption", "add caption", "caption",
    "añadir un comentario", "añadir un pie de foto", "añade un comentario",
    "ajouter une légende", "bildunterschrift hinzufügen", "aggiungi didascalia",
    "adicionar legenda", "додати підпис", "додати опис", "添加说明", "添加描述"
]

private func captionLabel(_ label: String) -> Bool {
    labels.contains(label.lowercased().trimmingCharacters(in:
        CharacterSet.whitespacesAndNewlines.union(CharacterSet(charactersIn: ".…"))))
}

private func attr(_ item: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(item, key as CFString, &value) == .success else { return nil }
    return value
}
private func element(_ item: AXUIElement, _ key: String) -> AXUIElement? {
    guard let value = attr(item, key), CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}
private func children(_ item: AXUIElement) -> [AXUIElement] {
    (attr(item, kAXChildrenAttribute) as? [AXUIElement]) ?? []
}
private func isCaption(_ item: AXUIElement) -> Bool {
    guard attr(item, kAXRoleAttribute) as? String == kAXTextAreaRole else { return false }
    return [kAXPlaceholderValueAttribute, kAXDescriptionAttribute, kAXTitleAttribute].contains {
        guard let label = attr(item, $0) as? String else { return false }
        return captionLabel(label)
    }
}
private func isBlank(_ item: AXUIElement) -> Bool {
    (attr(item, kAXNumberOfCharactersAttribute) as? NSNumber)?.intValue == 0
}
private func pasteMenu(_ app: AXUIElement) -> AXUIElement? {
    guard let bar = element(app, kAXMenuBarAttribute) else { return nil }
    for top in children(bar).dropFirst() {
        guard let menu = children(top).first, attr(menu, kAXRoleAttribute) as? String == kAXMenuRole else { continue }
        for item in children(menu) {
            guard (attr(item, kAXMenuItemCmdCharAttribute) as? String)?.uppercased() == "V",
                  (attr(item, kAXMenuItemCmdModifiersAttribute) as? NSNumber)?.intValue == 0,
                  (attr(item, kAXEnabledAttribute) as? Bool) == true else { continue }
            return item
        }
    }
    return nil
}
private func eligible(active: Bool, intact: Bool, caption: Bool, blank: Bool, sameField: Bool) -> Bool {
    active && intact && caption && blank && sameField
}

private func insert(revision: Int, pid: pid_t, digest: String) {
    guard let target = NSRunningApplication(processIdentifier: pid), target.isActive,
          target.bundleIdentifier == telegram else { return }
    let board = NSPasteboard.general
    func original() -> Bool {
        board.changeCount == revision && board.types?.contains(.png) == true
            && board.types?.contains(stamp) == true && board.string(forType:stamp) == digest
            && board.changeCount == revision
    }
    func prepareText() -> Int? {
        guard original(), target.isActive, let payload = board.data(forType:captionType),
              !payload.isEmpty, payload.count <= 2_000_000,
              SHA256.hash(data:payload).map({String(format:"%02x",$0)}).joined() == digest,
              original(), target.isActive else { return nil }
        board.clearContents()
        let next = board.declareTypes([captionType], owner:nil)
        guard board.setData(payload,forType:captionType), board.changeCount == next else { return nil }
        return next
    }
    guard original() else { return }
    guard AXIsProcessTrusted() else {
        // A second manual paste works without granting any permissions.
        Thread.sleep(forTimeInterval: 0.45)
        _ = prepareText()
        return
    }
    let app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.35)
    let deadline = ProcessInfo.processInfo.systemUptime + 4
    while ProcessInfo.processInfo.systemUptime < deadline {
        guard target.isActive, original() else { return }
        guard let field = element(app,kAXFocusedUIElementAttribute), isCaption(field),
              let window = element(app,kAXFocusedWindowAttribute) else {
            Thread.sleep(forTimeInterval: 0.06)
            continue
        }
        guard isBlank(field) else { return }
        Thread.sleep(forTimeInterval: 0.12)
        func ready(_ intact: Bool) -> Bool {
            guard let focus = element(app,kAXFocusedUIElementAttribute),
                  let current = element(app,kAXFocusedWindowAttribute) else { return false }
            return eligible(active:target.isActive, intact:intact, caption:isCaption(focus),
                blank:isBlank(focus), sameField:CFEqual(field,focus) && CFEqual(window,current))
        }
        guard ready(original()), let next = prepareText(),
              let paste = pasteMenu(app), ready(board.changeCount == next),
              board.changeCount == next, target.isActive else { return }
        _ = AXUIElementPerformAction(paste, kAXPressAction as CFString)
        return
    }
}

private let args = CommandLine.arguments
if args.contains("--test-policy") {
    for label in ["Добавить подпись...", "Add a caption…", "Caption"] { precondition(captionLabel(label)) }
    for label in ["", "Сообщение...", "Search", "Написать сообщение", "Message", "Поиск"] { precondition(!captionLabel(label)) }
    for bits in 0..<32 {
        precondition(eligible(active:bits & 1 != 0, intact:bits & 2 != 0, caption:bits & 4 != 0,
                             blank:bits & 8 != 0, sameField:bits & 16 != 0) == (bits == 31))
    }
    print("Photo caption safeguards passed")
} else if args.contains("--access-status") {
    print(AXIsProcessTrusted() ? "allowed" : "not-authorized")
} else if args.contains("--setup") || args.count == 1 {
    _ = NSApplication.shared
    let prompt = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
    _ = AXIsProcessTrustedWithOptions([prompt:true] as CFDictionary)
    RunLoop.current.run(until: Date().addingTimeInterval(0.65))
} else if args.count == 5, args[1] == "--caption", let revision = Int(args[2]),
          let pid = pid_t(args[3]), args[4].count == 64 {
    insert(revision:revision, pid:pid, digest:args[4])
} else { exit(2) }
