# 内置（默认）主题：章号/章名居中、章名下樱桃红短线。
# 只作用于没有皮肤、没有自定义样式表的内置主题。运行目录：src/App/Sources
import pathlib
p = pathlib.Path('Reader/ReaderModel.swift')
s = p.read_text()

old_title = '        if style?.chapterTitle.hidden == true { shownTitle = number ?? "" }\n'
new_title = old_title + '        if skin == nil, style == nil, !shownTitle.isEmpty { shownTitle += "\\n━━" }\n'
assert s.count(old_title) == 1, 'shownTitle line not found'
s = s.replace(old_title, new_title, 1)

old_call = '        emboldenTitle(content, typography: typography, skin: skin, numberLength: numberLength, theme: theme)\n        return content\n'
new_call = ('        emboldenTitle(content, typography: typography, skin: skin, numberLength: numberLength, theme: theme)\n'
            '        if skin == nil, style == nil { cherryDecor(content, typography: typography, theme: theme, numberLength: numberLength) }\n'
            '        return content\n')
assert s.count(old_call) == 1, 'emboldenTitle call not found'
s = s.replace(old_call, new_call, 1)

func = r'''
    /// 内置主题的章头装饰：居中、樱桃红章号与短线
    private static func cherryDecor(_ content: ChapterAttributedText, typography: ReaderTypography,
                                    theme: ReaderThemeSpec, numberLength: Int) {
        guard let text = content.text as? NSMutableAttributedString else { return }
        let titleLength = min(content.offsets.titleLength, text.length)
        guard titleLength > 0 else { return }
        let cherry = theme.isDark ? UIColor(hex: 0xE5485C) : UIColor(hex: 0xC8102E)
        let body = CGFloat(typography.fontSize)
        let ns = text.string as NSString
        let titleRange = NSRange(location: 0, length: titleLength)
        var styled: [(NSRange, NSParagraphStyle)] = []
        text.enumerateAttribute(.paragraphStyle, in: titleRange, options: []) { value, range, _ in
            let p = ((value as? NSParagraphStyle)?.mutableCopy() as? NSMutableParagraphStyle) ?? NSMutableParagraphStyle()
            p.alignment = .center
            styled.append((range, p))
        }
        for (range, p) in styled { text.addAttribute(.paragraphStyle, value: p, range: range) }
        let numbered = min(numberLength, titleLength)
        if numbered > 0 {
            text.addAttributes([.foregroundColor: cherry, .kern: round(body * 0.68) * 0.4],
                               range: NSRange(location: 0, length: numbered))
        }
        let decor = ns.range(of: "━━", options: .backwards, range: titleRange)
        if decor.location != NSNotFound {
            let nameStart = min(numbered, decor.location)
            let nameRange = NSRange(location: nameStart, length: decor.location - nameStart)
            if nameRange.length > 0,
               let p = (text.attribute(.paragraphStyle, at: nameStart, effectiveRange: nil) as? NSParagraphStyle)?
                   .mutableCopy() as? NSMutableParagraphStyle {
                p.paragraphSpacing = round(body * 0.5)
                text.addAttribute(.paragraphStyle, value: p, range: nameRange)
            }
            let line = NSMutableParagraphStyle()
            line.alignment = .center
            line.paragraphSpacing = round(body * 1.7)
            let end = min(titleLength, NSMaxRange(decor) + 1)
            text.addAttributes([.foregroundColor: cherry, .kern: 0, .paragraphStyle: line,
                                .font: UIFont.systemFont(ofSize: round(body * 0.9), weight: .regular)],
                               range: NSRange(location: decor.location, length: end - decor.location))
        }
    }
'''
anchor = '    private static func look(_ item: ReaderTextStyle, typography: ReaderTypography, base: UIColor) -> ParagraphLook {\n'
assert s.count(anchor) == 1, 'look() anchor not found'
s = s.replace(anchor, func.lstrip('\n') + '\n' + anchor, 1)
p.write_text(s)
print('default theme cherry decor applied')

# ---- 阅读时隐藏状态栏（时间/电量/信号）----
# SwiftUI .statusBarHidden 与透明高层窗口真机都不生效；改为运行时替换主窗口根控制器的 prefersStatusBarHidden
sb = pathlib.Path('Shell/StatusBarHider.swift')
sb.write_text('''import UIKit
import ObjectiveC

/// 阅读时隐藏状态栏。SwiftUI 的 .statusBarHidden 和高层透明窗口在真机上都不生效，
/// 这里直接改主窗口根控制器（及其类）的 prefersStatusBarHidden / childForStatusBarHidden，再请求刷新
@MainActor
enum StatusBarHider {
    nonisolated(unsafe) static var hidden = false
    nonisolated(unsafe) private static var patched = Set<ObjectIdentifier>()

    @discardableResult
    static func set(_ value: Bool) -> String {
        hidden = value
        var notes: [String] = []
        for scene in UIApplication.shared.connectedScenes {
            guard let scene = scene as? UIWindowScene else { continue }
            for window in scene.windows {
                guard let root = window.rootViewController else {
                    notes.append("\\(Int(window.windowLevel.rawValue))/\\(String(describing: type(of: window)).prefix(14))/-\\(window.isHidden ? "h" : "")")
                    continue
                }
                if root is IslandStatusController {
                    root.setNeedsStatusBarAppearanceUpdate()
                    root.setNeedsUpdateOfHomeIndicatorAutoHidden()
                    notes.append("\\(Int(window.windowLevel.rawValue))/Island/\\(root.prefersStatusBarHidden ? "H" : "S")")
                    continue
                }
                patch(type(of: root))
                notes.append("\\(Int(window.windowLevel.rawValue))/\\(String(describing: type(of: root)).prefix(18))/\\(root.prefersStatusBarHidden ? "H" : "S")\\(window.isKeyWindow ? "*" : "")")
                var vc: UIViewController? = root
                while let c = vc {
                    patch(type(of: c))
                    c.setNeedsStatusBarAppearanceUpdate()
                    c.setNeedsUpdateOfHomeIndicatorAutoHidden()
                    vc = c.presentedViewController
                }
            }
        }
        return notes.joined(separator: " ")
    }

    nonisolated private static func patch(_ cls: AnyClass) {
        let id = ObjectIdentifier(cls)
        guard !patched.contains(id) else { return }
        patched.insert(id)
        let hiddenSel = #selector(getter: UIViewController.prefersStatusBarHidden)
        let origHidden = class_getMethodImplementation(cls, hiddenSel)
        typealias BoolFn = @convention(c) (AnyObject, Selector) -> Bool
        let callHidden = unsafeBitCast(origHidden, to: BoolFn.self)
        let hiddenBlock: @convention(block) (AnyObject) -> Bool = { obj in
            StatusBarHider.hidden || callHidden(obj, hiddenSel)
        }
        class_replaceMethod(cls, hiddenSel, imp_implementationWithBlock(hiddenBlock), "B@:")

        let childSel = #selector(getter: UIViewController.childForStatusBarHidden)
        let origChild = class_getMethodImplementation(cls, childSel)
        typealias ObjFn = @convention(c) (AnyObject, Selector) -> UIViewController?
        let callChild = unsafeBitCast(origChild, to: ObjFn.self)
        let childBlock: @convention(block) (AnyObject) -> UIViewController? = { obj in
            StatusBarHider.hidden ? nil : callChild(obj, childSel)
        }
        class_replaceMethod(cls, childSel, imp_implementationWithBlock(childBlock), "@@:")

        let homeSel = #selector(getter: UIViewController.prefersHomeIndicatorAutoHidden)
        let origHome = class_getMethodImplementation(cls, homeSel)
        let callHome = unsafeBitCast(origHome, to: BoolFn.self)
        let homeBlock: @convention(block) (AnyObject) -> Bool = { obj in
            StatusBarHider.hidden || callHome(obj, homeSel)
        }
        class_replaceMethod(cls, homeSel, imp_implementationWithBlock(homeBlock), "B@:")
    }
}

/// 灵动岛窗口的根控制器：iOS 26 上没有根控制器的最高层窗口也会决定状态栏（按默认显示），
/// 所以给它一个透明、不接收点按的根控制器，状态栏偏好转给主窗口，阅读时直接隐藏
final class IslandStatusController: UIViewController {
    override func loadView() {
        view = UIView()
        view.backgroundColor = .clear
        view.isUserInteractionEnabled = false
    }
    private var main: UIViewController? {
        view.window?.windowScene?.windows.first { $0.windowLevel == .normal && $0.rootViewController != nil }?.rootViewController
    }
    override var prefersStatusBarHidden: Bool { StatusBarHider.hidden || (main?.prefersStatusBarHidden ?? false) }
    override var preferredStatusBarStyle: UIStatusBarStyle { main?.preferredStatusBarStyle ?? .default }
    override var preferredStatusBarUpdateAnimation: UIStatusBarAnimation { .fade }
    override var prefersHomeIndicatorAutoHidden: Bool { StatusBarHider.hidden }
}
''')
rc = pathlib.Path('Reader/ReaderContainer.swift')
c = rc.read_text()
a1 = '{ _, v in app.readerBarsHidden = !v }'
a2 = '.onDisappear { app.readerBarsHidden = false }'
assert c.count(a1) == 1 and c.count(a2) == 1, 'reader status hooks not found'
c = c.replace(a1, '{ _, v in app.readerBarsHidden = !v; StatusBarHider.set(!v) }', 1)
c = c.replace(a2, '.onDisappear { app.readerBarsHidden = false; StatusBarHider.set(false) }', 1)
rc.write_text(c)
print('status bar hider window added')

iw = pathlib.Path('Shell/IslandWindow.swift')
w = iw.read_text()
anchor = '        window.addSubview(host.view)\n'
assert w.count(anchor) == 1, 'island addSubview anchor not found'
w = w.replace(anchor, '        window.rootViewController = IslandStatusController()\n' + anchor, 1)
iw.write_text(w)
print('island window status controller added')

# ---- 滚动模式：点上方/下方不翻页，任意位置点按都只呼出/收起菜单 ----
vc = pathlib.Path('Reader/VerticalController.swift')
v = vc.read_text()
tap_old = '        if model.menuVisible || (y > height / 3 && y < height * 2 / 3) {\n            onCenterTap?()\n            return\n        }\n'
assert v.count(tap_old) == 1, 'vertical tap anchor not found'
v = v.replace(tap_old, '        _ = y\n        onCenterTap?()\n        return\n', 1)
vc.write_text(v)
print('vertical tap = menu only')
