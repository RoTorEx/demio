import AppKit
import ApplicationServices
import Carbon

struct InputFailure: Error {
    let message: String
    var offRoute = false
}

enum NativeInput {
    static func run(_ arguments: [String]) throws {
        if arguments != ["check"] && arguments.first != "chrome-closed" {
            try checkDesktop()
        }
        guard AXIsProcessTrusted(), CGPreflightPostEventAccess() else {
            throw InputFailure(message: "Allow Accessibility for the app running Demio in System Settings.")
        }
        if arguments == ["check"] || arguments == ["desktop"] { return }
        guard let operation = arguments.first else {
            throw InputFailure(message: "Invalid native input command.")
        }
        let pace = try InputPace.load()
        switch operation {
        case "address", "close-tab", "tab-address", "new-tab":
            let takesText = operation == "address" || operation == "close-tab"
            guard arguments.count == (takesText ? 3 : 2), let pid = pid_t(arguments[1]) else {
                throw InputFailure(message: "Invalid rehearsal Chrome process.")
            }
            let target = try ActiveWindow(pid: pid, bundle: "com.google.Chrome", pace: pace)
            if operation == "address" {
                let text = try singleLine(arguments[2])
                let address = try target.chromeAddressBar()
                try target.click(address)
                try target.key(CGKeyCode(kVK_ANSI_A), flags: .maskCommand, focused: address)
                try target.type(text, focused: address, submit: true)
            } else if operation == "tab-address" {
                print(attribute(try target.chromeAddressBar(), kAXValueAttribute) as? String ?? "")
            } else if operation == "new-tab" {
                let button = try target.find("Chrome new tab button") { element, role in
                    role == "AXButton" && names(of: element).contains { name in
                        name.caseInsensitiveCompare("New Tab") == .orderedSame
                    }
                }
                try target.click(button)
            } else {
                try target.closeTab(titled: singleLine(arguments[2]))
            }
        case "selected-tab", "select-tab", "downloads":
            guard arguments.count == (operation == "downloads" ? 2 : 3),
                  let pid = pid_t(arguments[1]) else {
                throw InputFailure(message: "Invalid rehearsal Chrome shortcut.")
            }
            let target = try ActiveWindow(pid: pid, bundle: "com.google.Chrome", pace: pace)
            if operation == "selected-tab" {
                guard let count = Int(arguments[2]), (1..<300).contains(count) else {
                    throw InputFailure(message: "The expected Chrome tab count is missing.")
                }
                let selection = try target.selectedChromeTab(count: count)
                let data = try JSONSerialization.data(withJSONObject: [selection.index, selection.names])
                print(String(decoding: data, as: UTF8.self))
            } else if operation == "select-tab" {
                try target.verifySingleWindow()
                guard let number = Int(arguments[2]), (1...8).contains(number) else {
                    throw InputFailure(message: "Select a Chrome tab from 1 to 8.")
                }
                let tabs = target.chromeTabs(limit: number)
                guard tabs.count == number else {
                    throw InputFailure(message: "The expected tab is unavailable in Chrome.", offRoute: true)
                }
                try target.click(tabs[number - 1], requireWindowHit: true) {
                    try target.verifySingleWindow()
                }
            } else {
                try target.verifySingleWindow()
                try target.key(CGKeyCode(kVK_ANSI_J), flags: [.maskCommand, .maskShift])
            }
        case "chrome-closed":
            guard arguments.count == 2, let pid = pid_t(arguments[1]), pid > 1 else {
                throw InputFailure(message: "Invalid rehearsal Chrome process.")
            }
            if let running = NSRunningApplication(processIdentifier: pid), !running.isTerminated {
                let app = AXUIElementCreateApplication(pid)
                AXUIElementSetMessagingTimeout(app, 0.5)
                guard running.bundleIdentifier == "com.google.Chrome",
                      (attribute(app, kAXWindowsAttribute) as? [AXUIElement])?.isEmpty == true else {
                    throw InputFailure(message: "The owned Chrome window is still open.", offRoute: true)
                }
            }
        case "terminal", "terminal-text", "terminal-key", "terminal-scroll":
            let command = operation == "terminal"
            guard command ? (4...5).contains(arguments.count) : arguments.count == 4 else {
                throw InputFailure(message: "The rehearsal Terminal bounds are missing.")
            }
            let marker = command ? arguments.dropFirst(4).first : arguments[3]
            let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? 0
            let target = try ActiveWindow(pid: pid, bundle: "com.apple.Terminal", pace: pace, marker: marker)
            try target.verifyTerminalBounds(arguments[command ? 3 : 2])
            let input = try target.focusedElement()
            if operation == "terminal-scroll" {
                guard let distance = Int(arguments[1]), (1...2400).contains(distance.magnitude) else {
                    throw InputFailure(message: "Scroll by 1 to 2400 pixels in either direction.")
                }
                try target.scroll(distance, over: input)
            } else if operation == "terminal-key" {
                guard let code = terminalKeys[arguments[1]] else {
                    throw InputFailure(message: "Unsupported rehearsal Terminal key.")
                }
                try target.key(CGKeyCode(code), focused: input)
            } else if command {
                let text = try singleLine(arguments[2])
                if arguments[1] == "click" {
                    try target.click(input) { try target.verify(focused: input) }
                }
                try target.key(CGKeyCode(kVK_ANSI_U), flags: .maskControl, focused: input)
                try target.type(text, focused: input, submit: true)
            } else {
                try target.type(singleLine(arguments[1]), focused: input, submit: false)
            }
        default:
            throw InputFailure(message: "Unknown native input command.")
        }
    }

    private static let terminalKeys = [
        "up": kVK_UpArrow, "down": kVK_DownArrow, "left": kVK_LeftArrow, "right": kVK_RightArrow,
        "enter": kVK_Return, "esc": kVK_Escape, "tab": kVK_Tab, "space": kVK_Space,
        "backspace": kVK_Delete, "home": kVK_Home, "end": kVK_End,
        "page-up": kVK_PageUp, "page-down": kVK_PageDown,
    ]

    private static func singleLine(_ text: String) throws -> String {
        guard !text.isEmpty, !text.unicodeScalars.contains(where: { CharacterSet.controlCharacters.contains($0) }) else {
            throw InputFailure(message: "Native input requires one line of text.")
        }
        return text
    }

    private static func checkDesktop() throws {
        let session = CGSessionCopyCurrentDictionary() as? [String: Any]
        let foreground = NSWorkspace.shared.frontmostApplication?.bundleIdentifier
        if session?["CGSSessionScreenIsLocked"] as? Bool == true
            || foreground == "com.apple.loginwindow" || foreground == "com.apple.ScreenSaver.Engine" {
            throw InputFailure(message: "The Mac is locked. Unlock the screen before starting or continuing.", offRoute: true)
        }
        guard session?[kCGSessionOnConsoleKey] as? Bool == true,
              session?[kCGSessionLoginDoneKey] as? Bool == true else {
            throw InputFailure(message: "Open Demio in a logged-in macOS desktop session.", offRoute: true)
        }
    }
}

private struct InputPace: Decodable {
    let typing_speed: Double?
    let pointer_speed: Double?
    let scroll_speed: Double?

    var typingDelay: TimeInterval { 0.09 / (typing_speed ?? 1) }
    var pointerDelay: TimeInterval { 0.026 / (pointer_speed ?? 1) }
    var scrollDelay: TimeInterval { 0.029 / (scroll_speed ?? 1) }

    static func load() throws -> Self {
        let json = ProcessInfo.processInfo.environment["DEMIO_INPUT"] ?? "{}"
        let pace = try JSONDecoder().decode(Self.self, from: Data(json.utf8))
        let speeds = [pace.typing_speed, pace.pointer_speed, pace.scroll_speed].compactMap { $0 }
        guard speeds.allSatisfy({ (0.25...4).contains($0) }) else {
            throw InputFailure(message: "Input speeds must be between 0.25 and 4.")
        }
        return pace
    }
}

private func attribute(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success else { return nil }
    return value
}

private func elementAttribute(_ element: AXUIElement, _ name: String) -> AXUIElement? {
    guard let value = attribute(element, name), CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}

private func names(of element: AXUIElement) -> [String] {
    [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { attribute(element, $0) as? String }
}

private struct ActiveWindow {
    let pid: pid_t
    let app: AXUIElement
    let window: AXUIElement
    let pace: InputPace
    let marker: String?
    let source = CGEventSource(stateID: .privateState)
    private let stopPath = ProcessInfo.processInfo.environment["DEMIO_SESSION_DIR"].map {
        URL(fileURLWithPath: $0).appendingPathComponent("stopping").path
    }

    init(pid: pid_t, bundle: String, pace: InputPace, marker: String? = nil) throws {
        guard pid > 1, NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
              NSRunningApplication(processIdentifier: pid)?.bundleIdentifier == bundle else {
            throw InputFailure(message: "Return to the rehearsal window.", offRoute: true)
        }
        self.pid = pid
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 0.5)
        guard let window = elementAttribute(app, kAXFocusedWindowAttribute) else {
            throw InputFailure(message: "The rehearsal window is unavailable.", offRoute: true)
        }
        self.app = app
        self.window = window
        self.pace = pace
        self.marker = marker
        try verify()
    }

    func verify(focused expected: AXUIElement? = nil) throws {
        if let stopPath, FileManager.default.fileExists(atPath: stopPath) {
            throw InputFailure(message: "Scenario stopped.")
        }
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
              let current = elementAttribute(app, kAXFocusedWindowAttribute), CFEqual(window, current) else {
            throw InputFailure(message: "Return to the rehearsal window.", offRoute: true)
        }
        if let marker, !names(of: window).contains(where: { $0.contains(marker) }) {
            throw InputFailure(message: "Return to the named rehearsal Terminal tab.", offRoute: true)
        }
        if let expected {
            guard let actual = elementAttribute(app, kAXFocusedUIElementAttribute), CFEqual(expected, actual) else {
                throw InputFailure(message: "Return to the rehearsal control before continuing.", offRoute: true)
            }
        }
    }

    func verifySingleWindow() throws {
        guard let windows = attribute(app, kAXWindowsAttribute) as? [AXUIElement],
              windows.contains(where: { CFEqual($0, window) }),
              windows.allSatisfy({ candidate in
                  if CFEqual(candidate, window) { return true }
                  // Chrome can expose an untitled auxiliary surface beside its browser window.
                  return attribute(candidate, kAXSubroleAttribute) as? String == kAXUnknownSubrole &&
                      attribute(candidate, kAXTitleAttribute) as? String == ""
              }) else {
            throw InputFailure(message: "Return to the single owned Chrome window.", offRoute: true)
        }
    }

    func focusedElement() throws -> AXUIElement {
        guard let element = elementAttribute(app, kAXFocusedUIElementAttribute),
              attribute(element, kAXRoleAttribute) as? String == "AXTextArea" else {
            throw InputFailure(message: "Focus the rehearsal Terminal prompt.", offRoute: true)
        }
        return element
    }

    private func controls(in root: AXUIElement, limit: Int,
                          matching: (AXUIElement, String) -> Bool) -> [AXUIElement] {
        var pending = [root]
        var matches: [AXUIElement] = []
        for _ in 0..<300 {
            guard let element = pending.popLast() else { break }
            let role = attribute(element, kAXRoleAttribute) as? String ?? ""
            if role == "AXWebArea" { continue }
            if matching(element, role) {
                matches.append(element)
                if matches.count == limit { break }
            }
            let children = attribute(element, kAXChildrenAttribute) as? [AXUIElement] ?? []
            pending.append(contentsOf: children.reversed())
        }
        return matches
    }

    func find(_ label: String, in root: AXUIElement? = nil,
              matching: (AXUIElement, String) -> Bool) throws -> AXUIElement {
        guard let found = controls(in: root ?? window, limit: 1, matching: matching).first else {
            throw InputFailure(message: "\(label) is unavailable in the rehearsal window.")
        }
        return found
    }

    func chromeTabs(limit: Int) -> [AXUIElement] {
        controls(in: window, limit: limit) { element, role in
            role == "AXTab" || (role == "AXRadioButton" &&
                attribute(element, kAXSubroleAttribute) as? String == "AXTabButton")
        }
    }

    func selectedChromeTab(count: Int) throws -> (index: Int, names: [String]) {
        for attempt in 0...5 {
            if attempt > 0 {
                // The selected tab can lag behind Chrome's page-open and page-close events.
                Thread.sleep(forTimeInterval: 0.12)
                try verify()
            }
            let tabs = chromeTabs(limit: count + 1)
            let selected = tabs.indices.filter { attribute(tabs[$0], kAXSelectedAttribute) as? Bool == true }
            if tabs.count == count, selected.count == 1, let index = selected.first {
                return (index + 1, names(of: tabs[index]))
            }
        }
        throw InputFailure(message: "Keep only the owned Chrome tabs in their original order.", offRoute: true)
    }

    func chromeAddressBar() throws -> AXUIElement {
        try find("Chrome address bar") { element, role in
            role == "AXTextField" && names(of: element).contains {
                $0.localizedCaseInsensitiveContains("address and search bar")
            }
        }
    }

    func closeTab(titled title: String) throws {
        let tab = try find("The selected rehearsal tab") { element, role in
            (role == "AXRadioButton" || role == "AXTab") &&
                attribute(element, kAXSelectedAttribute) as? Bool == true &&
                names(of: element).contains(where: {
                    // Chrome can append a live memory-usage description to the tab title.
                    $0 == title || $0.hasPrefix(title + " - ") || $0.hasPrefix(title + ", ")
                })
        }
        func closeButton() throws -> AXUIElement {
            try find("Chrome tab close button", in: tab) { element, role in
                role == "AXButton" && names(of: element).contains(where: {
                    $0 == "Close \(title)" || $0 == "Close tab" || $0 == "Close"
                })
            }
        }
        func verifyTab() throws {
            guard attribute(tab, kAXSelectedAttribute) as? Bool == true else {
                throw InputFailure(message: "Return to the rehearsal tab in Chrome.", offRoute: true)
            }
        }
        if let button = try? closeButton() {
            try click(button, beforePress: verifyTab)
            return
        }
        try move(to: center(of: tab))
        Thread.sleep(forTimeInterval: 0.18)
        try click(closeButton(), beforePress: verifyTab)
    }

    func bounds(of element: AXUIElement) throws -> CGRect {
        guard let position = attribute(element, kAXPositionAttribute), CFGetTypeID(position) == AXValueGetTypeID(),
              let size = attribute(element, kAXSizeAttribute), CFGetTypeID(size) == AXValueGetTypeID() else {
            throw InputFailure(message: "The rehearsal control has no visible bounds.")
        }
        var point = CGPoint.zero
        var dimensions = CGSize.zero
        guard AXValueGetValue(position as! AXValue, .cgPoint, &point),
              AXValueGetValue(size as! AXValue, .cgSize, &dimensions),
              dimensions.width > 0, dimensions.height > 0 else {
            throw InputFailure(message: "The rehearsal control is hidden.")
        }
        return CGRect(origin: point, size: dimensions)
    }

    func center(of element: AXUIElement) throws -> CGPoint {
        let frame = try bounds(of: element)
        return CGPoint(x: frame.midX, y: frame.midY)
    }

    func verifyTerminalBounds(_ text: String) throws {
        let expected = text.split(separator: ",").compactMap { Double($0.trimmingCharacters(in: .whitespaces)) }
        let frame = try bounds(of: window)
        let actual = [frame.minX, frame.minY, frame.maxX, frame.maxY]
        guard expected.count == actual.count,
              zip(expected, actual).allSatisfy({ pair in abs(pair.0 - Double(pair.1)) <= 2 }) else {
            throw InputFailure(message: "Return to the rehearsal Terminal window.", offRoute: true)
        }
    }

    func move(to destination: CGPoint) throws {
        let start = CGEvent(source: nil)?.location ?? destination
        for frame in 1...18 {
            try verify()
            let progress = Double(frame) / 18
            let eased = progress * progress * (3 - 2 * progress)
            let position = CGPoint(x: start.x + (destination.x - start.x) * eased,
                                   y: start.y + (destination.y - start.y) * eased)
            CGWarpMouseCursorPosition(position)
            CGEvent(mouseEventSource: source, mouseType: .mouseMoved,
                    mouseCursorPosition: position, mouseButton: .left)?.postToPid(pid)
            Thread.sleep(forTimeInterval: pace.pointerDelay)
        }
    }

    func click(_ control: AXUIElement, requireWindowHit: Bool = false,
               beforePress: () throws -> Void = {}) throws {
        for _ in 0..<2 {
            let position = try center(of: control)
            try move(to: position)
            try verify()
            guard try bounds(of: control).contains(position) else { continue }
            try verifyPointer(at: position, requireWindowHit: requireWindowHit)
            try beforePress()
            for kind in [CGEventType.leftMouseDown, .leftMouseUp] {
                guard let event = CGEvent(mouseEventSource: source, mouseType: kind,
                                          mouseCursorPosition: position, mouseButton: .left) else {
                    throw InputFailure(message: "Could not create a mouse click.")
                }
                event.setIntegerValueField(.mouseEventClickState, value: 1)
                event.post(tap: .cghidEventTap)
            }
            Thread.sleep(forTimeInterval: 0.15)
            return
        }
        throw InputFailure(message: "The rehearsal control moved. Return to it before continuing.", offRoute: true)
    }

    private func verifyPointer(at position: CGPoint, requireWindowHit: Bool = false) throws {
        var hit: AXUIElement?
        var hitPID: pid_t = 0
        let system = AXUIElementCreateSystemWide()
        guard AXUIElementCopyElementAtPosition(system, Float(position.x), Float(position.y), &hit) == .success,
              let hit, AXUIElementGetPid(hit, &hitPID) == .success, hitPID == pid else {
            throw InputFailure(message: "Uncover the rehearsal control before continuing.", offRoute: true)
        }
        if requireWindowHit, !CFEqual(hit, window),
           elementAttribute(hit, kAXWindowAttribute).map({ CFEqual($0, window) }) != true {
            throw InputFailure(message: "Uncover the tab in the rehearsal Chrome window, then choose Check route.", offRoute: true)
        }
    }

    func scroll(_ distance: Int, over control: AXUIElement) throws {
        let position = try center(of: control)
        try move(to: position)
        try verifyPointer(at: position)
        let frames = max(16, min(48, abs(distance) / 20))
        var sent = 0
        for frame in 1...frames {
            try verify(focused: control)
            let progress = Double(frame) / Double(frames)
            let traveled = Int((Double(distance) * progress * progress * (3 - 2 * progress)).rounded())
            if traveled != sent {
                guard let event = CGEvent(scrollWheelEvent2Source: source, units: .pixel, wheelCount: 1,
                                          wheel1: Int32(sent - traveled), wheel2: 0, wheel3: 0) else {
                    throw InputFailure(message: "Could not create a scroll event.")
                }
                event.location = position
                event.postToPid(pid)
                sent = traveled
            }
            Thread.sleep(forTimeInterval: pace.scrollDelay)
        }
    }

    func key(_ code: CGKeyCode, text: String = "", flags: CGEventFlags = [],
             focused: AXUIElement? = nil) throws {
        try verify(focused: focused)
        let units = Array(text.utf16)
        for isDown in [true, false] {
            guard let event = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: isDown) else {
                throw InputFailure(message: "Could not create a keystroke.")
            }
            event.flags = flags
            if !units.isEmpty {
                units.withUnsafeBufferPointer {
                    event.keyboardSetUnicodeString(stringLength: $0.count, unicodeString: $0.baseAddress)
                }
            }
            event.postToPid(pid)
        }
    }

    func type(_ text: String, focused: AXUIElement, submit: Bool) throws {
        for letter in text {
            try key(0, text: String(letter), focused: focused)
            Thread.sleep(forTimeInterval: pace.typingDelay)
        }
        if submit {
            try key(CGKeyCode(kVK_Return), focused: focused)
        }
    }
}
