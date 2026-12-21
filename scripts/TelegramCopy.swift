import AppKit
import CryptoKit
import ImageIO

struct Post: Decodable {
    struct Part: Decodable {
        let text: String
        let bold: Bool?
        let italic: Bool?
        let underline: Bool?
        let strikethrough: Bool?
        let spoiler: Bool?
        let code: Bool?
        let pre: Bool?
        let quote: Bool?
        let collapsed: Bool?
        let date: Int32?
        let mention: Int64?
        let customEmoji: Int64?
        let url: URL?

        func attributes() -> [NSAttributedString.Key:Any] {
            let mono = code == true || pre == true
            let face = bold == true ? (italic == true ? "Helvetica-BoldOblique" : "Helvetica-Bold")
                                    : (italic == true ? "Helvetica-Oblique" : "Helvetica")
            let font = mono ? NSFont.monospacedSystemFont(ofSize:14, weight:.regular)
                            : (NSFont(name:face, size:15) ?? .systemFont(ofSize:15))
            var attrs: [NSAttributedString.Key:Any] = [.font: font]
            if let url { attrs[.link] = url }
            if underline == true { attrs[.underlineStyle] = NSUnderlineStyle.single.rawValue }
            if strikethrough == true { attrs[.strikethroughStyle] = NSUnderlineStyle.single.rawValue }
            if mono || date != nil { attrs[.backgroundColor] = NSColor.quaternaryLabelColor }
            if mention != nil { attrs[.foregroundColor] = NSColor.linkColor }
            if quote == true {
                let style = NSMutableParagraphStyle()
                style.headIndent = 18
                style.firstLineHeadIndent = 18
                attrs[.paragraphStyle] = style
                attrs[.backgroundColor] = NSColor.controlAccentColor.withAlphaComponent(0.10)
            }
            if spoiler == true {
                attrs[.foregroundColor] = NSColor.gray
                attrs[.backgroundColor] = NSColor.gray
            }
            return attrs
        }
    }
    let segments: [Part]
    let image: String?
    let imageDigest: String?
}
enum Failure: Error { case clipboard, photo }
let telegramType = NSPasteboard.PasteboardType("TelegramTextPboardType")

let photoStamp = NSPasteboard.PasteboardType("local.telegramcopy.photo")
func sha256(_ bytes: Data) -> String {
    SHA256.hash(data:bytes).map({String(format:"%02x",$0)}).joined()
}

// Decode one still image and re-encode only pixels. Avoid copying EXIF/GPS,
// local paths, or any of the original file's other metadata into the bundle.
func prepareImage(_ input: URL, _ output: URL) throws {
    let allowed = ["public.png", "public.jpeg", "public.heic", "public.heif", "org.webmproject.webp"]
    guard input.isFileURL,
          let source = CGImageSourceCreateWithURL(input as CFURL, nil),
          let identifier = CGImageSourceGetType(source) as String?, allowed.contains(identifier),
          CGImageSourceGetCount(source) == 1,
          let properties = CGImageSourceCopyPropertiesAtIndex(source,0,nil) as? [CFString:Any],
          let w = properties[kCGImagePropertyPixelWidth] as? Int,
          let h = properties[kCGImagePropertyPixelHeight] as? Int,
          min(w,h) > 0, max(w,h) <= 16384, w*h <= 50_000_000,
          max(w,h) <= 20 * min(w,h) else { throw Failure.photo }
    let options: [CFString:Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: min(4096, max(w,h)),
        kCGImageSourceShouldCacheImmediately: true
    ]
    guard let pixels = CGImageSourceCreateThumbnailAtIndex(source,0,options as CFDictionary),
          CGImageSourceGetStatusAtIndex(source,0) == .statusComplete,
          let result = CGImageDestinationCreateWithURL(output as CFURL, "public.png" as CFString, 1, nil)
          else { throw Failure.photo }
    CGImageDestinationAddImage(result,pixels,nil)
    guard CGImageDestinationFinalize(result) else { throw Failure.photo }
    print("Photo \(pixels.width) × \(pixels.height)")
}

// Fulfil a single PNG paste on demand. Never read arbitrary clipboard content.
// The text action and the existing Telegram Draft helper remain independent.
final class PhotoPaste: NSObject {
    private static var pending: PhotoPaste?
    let photo: Data
    let digest: String
    let helper: URL
    var revision = -1
    var quit = false
    var timer: Timer?
    var fulfilled = false

    init(photo:Data, digest:String, helper:URL, quit:Bool) {
        self.photo = photo
        self.digest = digest
        self.helper = helper
        self.quit = quit
    }

    func register(_ board:NSPasteboard, native: Data) throws {
        if let old = Self.pending { old.quit = false; old.finish() }
        Self.pending = self
        revision = board.declareTypes([.png,telegramType,photoStamp],owner:self)
        guard board.setData(native,forType:telegramType),
              board.setString(digest,forType:photoStamp),
              board.changeCount == revision else { finish(); throw Failure.clipboard }
        // Never keep a background job or an unfulfilled image after a timeout.
        timer = Timer.scheduledTimer(withTimeInterval: 180, repeats:false) { [weak self] _ in
            guard let self else { return }
            if board.changeCount == self.revision && !self.fulfilled {
                board.setData(self.photo,forType:.png)
            }
            self.finish()
        }
    }

    @objc func pasteboard(_ sender:NSPasteboard, provideDataForType type:NSPasteboard.PasteboardType) {
        guard type == .png, sender.changeCount == revision, !fulfilled else { return }
        fulfilled = true
        guard sender.setData(photo,forType:.png),
              let target = NSWorkspace.shared.frontmostApplication,
              target.bundleIdentifier == "ru.keepcoder.Telegram" else {
            DispatchQueue.main.async { self.finish() }
            return
        }
        let pid = target.processIdentifier
        DispatchQueue.main.asyncAfter(deadline:.now()+0.16) {
            guard self === Self.pending, sender.changeCount == self.revision, target.isActive else {
                self.finish()
                return
            }
            let config = NSWorkspace.OpenConfiguration()
            config.activates = false
            config.createsNewApplicationInstance = true
            config.arguments = ["--caption",String(self.revision),String(pid),self.digest]
            NSWorkspace.shared.openApplication(at:self.helper, configuration:config) { _,_ in
                DispatchQueue.main.async { self.finish() }
            }
        }
    }
    @objc func pasteboardChangedOwner(_ sender:NSPasteboard) {
        DispatchQueue.main.async { self.finish() }
    }
    func finish() {
        guard self === Self.pending else { return }
        timer?.invalidate()
        Self.pending = nil
        if quit { NSApp.terminate(nil) }
    }
}

final class Copier: NSObject {
    let source: Post
    let native: Data
    let photo: Data?
    var needsProvider: Bool { photo != nil && !source.segments.isEmpty }
    let rtf: Data
    let content: NSAttributedString
    var status: NSTextField?
    var verified = false

    override init() {
        let resources = Bundle.main.resourceURL!
        source = try! JSONDecoder().decode(Post.self, from: Data(contentsOf:resources.appendingPathComponent("Post.json")))
        native = try! Data(contentsOf:resources.appendingPathComponent("Telegram.bin"))
        if let name = source.image {
            guard name == "Photo.png", let bytes = try? Data(contentsOf:resources.appendingPathComponent(name)),
                  sha256(bytes) == source.imageDigest else { exit(1) }
            photo = bytes
        } else { photo = nil }
        let rich = NSMutableAttributedString(string:"")
        for part in source.segments {
            rich.append(NSAttributedString(string:part.text, attributes:part.attributes()))
        }
        content = rich
        rtf = try! rich.data(from:NSRange(location:0,length:rich.length),
                             documentAttributes:[.documentType:NSAttributedString.DocumentType.rtf])
        super.init()
    }

    func write(to paste: NSPasteboard = .general, nativeOnly: Bool = false, quit: Bool = false) throws {
        // The native Telegram type is an NSPasteboard name, not a UTI.
        // NSPasteboardItem rejects it, so declare it on NSPasteboard directly.
        if let photo {
            let handler = helperApplication("Caption")
            guard !needsProvider || handler != nil else { throw Failure.photo }
            paste.clearContents()
            if paste.name == NSPasteboard.general.name, needsProvider, let handler {
                let pending = PhotoPaste(photo:photo,digest:sha256(native),helper:handler,quit:quit)
                try pending.register(paste,native:native)
            } else {
                paste.declareTypes([.png,telegramType,photoStamp],owner:nil)
                guard paste.setData(native,forType:telegramType), paste.setData(photo,forType:.png),
                      paste.setString(sha256(native),forType:photoStamp), paste.data(forType:.png) == photo
                      else { throw Failure.clipboard }
            }
            guard paste.data(forType:telegramType) == native, let types = paste.types,
                  types.contains(.png), !types.contains(.string), !types.contains(.rtf), !types.contains(.html)
                  else { throw Failure.clipboard }
            return
        }
        paste.clearContents()
        if nativeOnly {
            // In Send, a client that cannot decode Telegram's formatting must not
            // silently substitute RTF or plain text (including exposed spoilers).
            paste.declareTypes([telegramType], owner:nil)
            // AppKit may add a dynamic UTI alias to this legacy type.
            guard paste.setData(native, forType:telegramType), let types = paste.types,
                  types.contains(telegramType), !types.contains(.string), !types.contains(.rtf), !types.contains(.html),
                  paste.data(forType:telegramType) == native else { throw Failure.clipboard }
            return
        }
        paste.declareTypes([telegramType,.rtf,.string],owner:nil)
        guard paste.setData(native,forType:telegramType),
              paste.setData(rtf,forType:.rtf),
              paste.setString(content.string,forType:.string),
              paste.data(forType:telegramType) == native,
              paste.string(forType:.string) == content.string,
              paste.data(forType:.rtf) == rtf else { throw Failure.clipboard }
    }

    #if !INSTANT_COPY
    @objc func copyPost(_ sender: NSButton) {
        verified = false
        do {
            try write()
            verified = true
            status?.stringValue = photo == nil ? "Copied with formatting. Paste with ⌘V." : "Photo copied. Paste in Telegram."
            status?.textColor = .systemGreen
        } catch {
            status?.stringValue = "Copy failed. Please try again."
            status?.textColor = .systemRed
        }
    }

    func makeButton() -> NSButton {
        let button = NSButton(title:"Copy for Telegram",target:self,action:#selector(copyPost(_:)))
        button.bezelStyle = .rounded
        button.controlSize = .large
        button.keyEquivalent = "\r"
        return button
    }
    #endif
}

#if !INSTANT_COPY
final class Preview: NSObject, NSApplicationDelegate {
    let copier = Copier()
    var window: NSWindow?

    @objc func prepareDraft() {
        launchDraft(copier:copier, quit:false)
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        let bounds = NSRect(x:0,y:0,width:650,height:min(730,(NSScreen.main?.visibleFrame.height ?? 800)-70))
        let frame = NSWindow(contentRect:bounds,styleMask:[.titled,.closable,.resizable,.miniaturizable],backing:.buffered,defer:false)
        frame.title = String(copier.content.string.prefix(80).prefix(while:{!$0.isNewline}))
        frame.isReleasedWhenClosed = false
        frame.contentMinSize = NSSize(width:520,height:320)
        let root = frame.contentView!
        let actions = NSStackView(views:[copier.makeButton()])
        actions.spacing = 8
        if let _ = Bundle.main.object(forInfoDictionaryKey:"TelegramDraftPath") {
            let send = NSButton(title:"Send",target:self,action:#selector(prepareDraft))
            send.bezelStyle = .rounded
            send.controlSize = .large
            actions.addArrangedSubview(send)
        }
        let status = NSTextField(labelWithString: "Telegram  ·  \(copier.content.string.count) characters")
        status.textColor = .secondaryLabelColor
        status.font = .systemFont(ofSize:13,weight:.medium)
        copier.status = status
        let scroll = NSTextView.scrollableTextView()
        scroll.hasVerticalScroller = true
        scroll.hasHorizontalScroller = false
        let view = scroll.documentView as! NSTextView
        view.isEditable = false
        view.isSelectable = false
        view.textContainerInset = NSSize(width:21,height:20)
        view.textContainer?.widthTracksTextView = true
        view.autoresizingMask = [.width]
        let preview = NSMutableAttributedString(attributedString:copier.content)
        copier.content.enumerateAttributes(in:NSRange(location:0,length:preview.length)) { attrs, range, _ in
            let style = (attrs[.paragraphStyle] as? NSParagraphStyle)?.mutableCopy() as? NSMutableParagraphStyle ?? NSMutableParagraphStyle()
            style.lineSpacing = 3
            style.paragraphSpacing = 2
            preview.addAttribute(.paragraphStyle, value:style, range:range)
            if attrs[.foregroundColor] == nil { preview.addAttribute(.foregroundColor,value:NSColor.labelColor,range:range) }
        }
        if let bytes = copier.photo, let image = NSImage(data:bytes) {
            let attachment = NSTextAttachment()
            let scale = min(1.0, min(440 / max(1,image.size.width),260 / max(1,image.size.height)))
            image.size = NSSize(width:image.size.width*scale,height:image.size.height*scale)
            attachment.image = image
            attachment.bounds = NSRect(origin:.zero,size:image.size)
            let header = NSMutableAttributedString(attachment:attachment)
            header.append(NSAttributedString(string:"\n\n"))
            preview.insert(header,at:0)
        }
        view.textStorage?.setAttributedString(preview)
        for sub in [status as NSView,actions,scroll] {
            sub.translatesAutoresizingMaskIntoConstraints = false
            root.addSubview(sub)
        }
        NSLayoutConstraint.activate([
            status.leadingAnchor.constraint(equalTo:root.leadingAnchor,constant:24),
            status.centerYAnchor.constraint(equalTo:actions.centerYAnchor),
            actions.trailingAnchor.constraint(equalTo:root.trailingAnchor,constant:-20),
            actions.topAnchor.constraint(equalTo:root.topAnchor,constant:14),
            scroll.topAnchor.constraint(equalTo:actions.bottomAnchor,constant:14),
            scroll.leadingAnchor.constraint(equalTo:root.leadingAnchor),
            scroll.trailingAnchor.constraint(equalTo:root.trailingAnchor),
            scroll.bottomAnchor.constraint(equalTo:root.bottomAnchor)
        ])
        frame.center()
        frame.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        window = frame
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}
#endif

let isSend = Bundle.main.object(forInfoDictionaryKey:"TelegramSendAction") as? Bool == true

func helperApplication(_ kind: String) -> URL? {
    guard let path = Bundle.main.object(forInfoDictionaryKey:"Telegram\(kind)Path") as? String,
          let expected = Bundle.main.object(forInfoDictionaryKey:"Telegram\(kind)Digest") as? String,
          let bundle = Bundle(path:path), bundle.bundleIdentifier?.hasPrefix("local.telegramcopy.\(kind.lowercased()).") == true,
          let file = bundle.executableURL,
          let bytes = try? Data(contentsOf: file),
          sha256(bytes) == expected
          else { return nil }
    return bundle.bundleURL
}

func unavailable() -> Never {
    let ru = Locale.preferredLanguages.first?.hasPrefix("ru") == true
    let alert = NSAlert()
    alert.messageText = ru ? "Не удалось открыть Telegram" : "Cannot open Telegram"
    alert.informativeText = ru ? "Проверь, что установлен Telegram для Mac. Для ручной вставки используй Copy for Telegram." :
        "Check that native Telegram for Mac is installed. Use Copy for Telegram for manual paste."
    NSApp.activate(ignoringOtherApps:true)
    alert.runModal()
    exit(1)
}

func launchDraft(copier: Copier, quit: Bool) {
    guard let url = helperApplication("Draft"),
          NSWorkspace.shared.urlForApplication(withBundleIdentifier:"ru.keepcoder.Telegram") != nil else { unavailable() }
    do { try copier.write(nativeOnly:true, quit:quit) } catch { unavailable() }
    let board = NSPasteboard.general
    let revision = board.changeCount
    guard board.data(forType:telegramType) == copier.native, board.changeCount == revision else { exit(1) }
    let configuration = NSWorkspace.OpenConfiguration()
    configuration.arguments = ["--draft", String(revision)]
    configuration.createsNewApplicationInstance = true
    configuration.activates = false
    NSWorkspace.shared.openApplication(at:url, configuration:configuration) { result, _ in
        DispatchQueue.main.async {
            guard result != nil else { unavailable() }
            if quit && !copier.needsProvider { NSApp.terminate(nil) }
        }
    }

}

func copyAndExit(_ copier:Copier) {
    if copier.needsProvider {
        _ = NSApplication.shared
        NSApp.setActivationPolicy(.accessory)
    }
    do { try copier.write(quit:true) } catch {
        fputs("Unable to copy the post.\n", stderr)
        exit(1)
    }
    if CommandLine.arguments.contains("--copy") {
        print("Verified native Telegram data and exact post.")
        fflush(stdout)
    }
    if copier.needsProvider { NSApp.run() }
}

if CommandLine.arguments.count == 4 && CommandLine.arguments[1] == "--prepare-image" {
    do {
        try prepareImage(URL(fileURLWithPath:CommandLine.arguments[2]),URL(fileURLWithPath:CommandLine.arguments[3]))
    } catch {
        fputs("Use a valid still PNG, JPEG, HEIC or WebP (up to 50 MP, 16384 px, aspect ratio 20:1).\n",stderr)
        exit(1)
    }
} else if CommandLine.arguments.contains("--isolated") {
    let paste = NSPasteboard.withUniqueName()
    defer { paste.releaseGlobally() }
    let copier = Copier()
    if isSend && helperApplication("Draft") == nil { exit(1) }
    do { try copier.write(to:paste, nativeOnly:isSend) } catch { exit(1) }
    guard let data = paste.data(forType:telegramType) else { exit(1) }
    FileHandle.standardOutput.write(data)
} else if CommandLine.arguments.contains("--readback") {
    // Limit readback to this exact public test post. Never print unrelated clipboard data.
    let copier = Copier()
    let paste = NSPasteboard.general
    let revision = paste.changeCount
    guard (paste.string(forType:.string) == copier.content.string || (copier.photo != nil && paste.string(forType:photoStamp) == sha256(copier.native))),
          let data = paste.data(forType:telegramType),
          data.starts(with:copier.native.prefix(7 + copier.content.string.utf8.count)),
          revision == paste.changeCount else {
        fputs("Clipboard does not contain this post in Telegram format.\n", stderr)
        exit(1)
    }
    FileHandle.standardOutput.write(data)
} else if isSend {
    let application = NSApplication.shared
    application.setActivationPolicy(.accessory)
    launchDraft(copier:Copier(), quit:true)
    application.run()
} else if CommandLine.arguments.contains("--copy") || Bundle.main.object(forInfoDictionaryKey:"TelegramCaptionOnly") as? Bool == true {
    copyAndExit(Copier())
} else {
    #if INSTANT_COPY
    copyAndExit(Copier())
    #else
    let application = NSApplication.shared
    if CommandLine.arguments.contains("--test-button") {
        let copier = Copier()
        copier.makeButton().performClick(nil)
        guard copier.verified else { exit(1) }
        print("Copy for Telegram button verified in the system clipboard.")
    } else {
        let preview = Preview()
        application.setActivationPolicy(.regular)
        application.delegate = preview
        application.run()
    }
    #endif
}
