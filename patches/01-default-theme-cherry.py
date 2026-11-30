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
# SwiftUI 的 .statusBarHidden 被导航栈截走不生效；改用一个带根控制器、点按穿透的透明高层窗口接管状态栏
sb = pathlib.Path('Shell/StatusBarHider.swift')
sb.write_text('''import UIKit

/// 阅读时隐藏状态栏：显示一个带根控制器的透明窗口（点按全部穿透），由它的 prefersStatusBarHidden 接管
@MainActor
enum StatusBarHider {
    private static var window: StatusBarWindow?

    static func set(_ hidden: Bool) {
        if hidden {
            if window == nil,
               let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first {
                let w = StatusBarWindow(windowScene: scene)
                w.rootViewController = StatusBarController()
                w.backgroundColor = .clear
                w.windowLevel = UIWindow.Level(rawValue: UIWindow.Level.normal.rawValue + 1)
                window = w
            }
            window?.isHidden = false
            window?.rootViewController?.setNeedsStatusBarAppearanceUpdate()
            window?.rootViewController?.setNeedsUpdateOfHomeIndicatorAutoHidden()
        } else {
            window?.isHidden = true
        }
    }
}

private final class StatusBarController: UIViewController {
    override func loadView() {
        view = UIView()
        view.backgroundColor = .clear
        view.isUserInteractionEnabled = false
    }
    override var prefersStatusBarHidden: Bool { true }
    override var preferredStatusBarUpdateAnimation: UIStatusBarAnimation { .fade }
    override var prefersHomeIndicatorAutoHidden: Bool { true }
}

private final class StatusBarWindow: UIWindow {
    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? { nil }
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
