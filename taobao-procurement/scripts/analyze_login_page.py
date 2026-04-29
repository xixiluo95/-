#!/usr/bin/env python3
"""分析淘宝登录页面的DOM结构，找出所有可点击元素"""
import time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

CHROME_USER_DATA = Path.home() / ".config" / "taobao-chrome"

def setup_driver():
    for f in ["SingletonLock", "SingletonSocket", "SingletonCookie"]:
        p = CHROME_USER_DATA / f
        if p.exists():
            p.unlink()
    chrome_options = Options()
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--window-size=1400,900")
    chrome_options.add_argument(f"--user-data-dir={CHROME_USER_DATA}")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option("useAutomationExtension", False)
    chrome_options.add_argument("--user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36")
    chromedriver_path = "/home/xixil/.wdm/drivers/chromedriver/linux64/146.0.7680.165/chromedriver-linux64/chromedriver"
    service = Service(chromedriver_path)
    driver = webdriver.Chrome(service=service, options=chrome_options)
    driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
        'source': 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
    })
    return driver

def main():
    driver = setup_driver()
    try:
        print("[1] 访问淘宝首页检查登录状态...")
        driver.get("https://www.taobao.com")
        time.sleep(5)
        print(f"    URL: {driver.current_url[:80]}")
        print(f"    标题: {driver.title}")

        ss1 = "/home/xixil/项目文件/AI个性电台/taobao-procurement/output/login_analysis_home.png"
        Path(ss1).parent.mkdir(parents=True, exist_ok=True)
        driver.save_screenshot(ss1)
        print(f"    截图: {ss1}")

        # 检查是否有登录弹窗
        print("\n[2] 检查登录弹窗元素...")
        popup_info = driver.execute_script("""
            var results = {
                has_login_popup: false,
                popup_elements: [],
                all_clickable: []
            };

            // 查找登录相关弹窗
            var possiblePopups = document.querySelectorAll('[class*="login"], [class*="modal"], [class*="dialog"], [class*="overlay"]');
            for (var i = 0; i < possiblePopups.length; i++) {
                var text = possiblePopups[i].textContent;
                if (text.includes('登录') || text.includes('验证码') || text.includes('手机号')) {
                    results.has_login_popup = true;
                    var rect = possiblePopups[i].getBoundingClientRect();
                    results.popup_elements.push({
                        tag: possiblePopups[i].tagName,
                        className: possiblePopups[i].className.slice(0, 60),
                        text_preview: text.slice(0, 100),
                        rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height}
                    });
                }
            }

            // 查找所有可点击元素（可见的、在页面中间区域的）
            var allEls = document.querySelectorAll('a, button, input, div, span');
            for (var i = 0; i < allEls.length; i++) {
                var rect = allEls[i].getBoundingClientRect();
                var text = allEls[i].textContent.trim();
                var clickable = allEls[i].onclick !== null ||
                               allEls[i].tagName === 'A' ||
                               allEls[i].tagName === 'BUTTON' ||
                               allEls[i].tagName === 'INPUT' ||
                               allEls[i].getAttribute('role') === 'button';

                if (clickable && rect.width > 10 && rect.height > 10 && rect.x > 0) {
                    if (text.length > 0 && text.length < 50) {
                        results.all_clickable.push({
                            tag: allEls[i].tagName,
                            text: text.slice(0, 40),
                            id: allEls[i].id,
                            className: (allEls[i].className || '').slice(0, 50),
                            type: allEls[i].type || '',
                            rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height}
                        });
                    }
                }
            }

            return results;
        """)

        print(f"    有登录弹窗: {popup_info['has_login_popup']}")
        if popup_info['popup_elements']:
            print(f"    弹窗元素:")
            for el in popup_info['popup_elements']:
                print(f"      - [{el['tag']}] {el['className']}")
                print(f"        文本: {el['text_preview']}")

        print(f"\n[3] 所有可见可点击元素 (共 {len(popup_info['all_clickable'])} 个):")
        for i, el in enumerate(popup_info['all_clickable'][:30], 1):
            print(f"    {i}. [{el['tag']}] {el['text']:<25} | id={el['id']:<15} | class={el['className']:<40} | rect=({el['rect']['x']:.0f},{el['rect']['y']:.0f})")

        # 访问独立登录页面
        print("\n[4] 访问独立登录页面...")
        driver.get("https://login.taobao.com/member/login.jhtml")
        time.sleep(5)
        print(f"    URL: {driver.current_url[:80]}")
        print(f"    标题: {driver.title}")

        ss2 = "/home/xixil/项目文件/AI个性电台/taobao-procurement/output/login_analysis_page.png"
        driver.save_screenshot(ss2)
        print(f"    截图: {ss2}")

        # 分析独立登录页面的元素
        print("\n[5] 分析独立登录页面元素...")
        login_elements = driver.execute_script("""
            var results = {
                login_mode: 'unknown',
                elements: []
            };

            // 检测当前是密码登录还是短信登录
            var tabs = document.querySelectorAll('a, span, div, li');
            for (var i = 0; i < tabs.length; i++) {
                var text = tabs[i].textContent.trim();
                if (text === '密码登录' || text === '短信登录') {
                    var computed = window.getComputedStyle(tabs[i]);
                    var isActive = computed.fontWeight === 'bold' ||
                                   computed.color.includes('255') ||
                                   tabs[i].className.includes('active');
                    results.elements.push({
                        type: 'login_tab',
                        text: text,
                        active: isActive,
                        className: tabs[i].className.slice(0, 60),
                        tag: tabs[i].tagName
                    });
                    if (isActive) results.login_mode = text;
                }
            }

            // 查找所有输入框
            var inputs = document.querySelectorAll('input');
            for (var i = 0; i < inputs.length; i++) {
                var rect = inputs[i].getBoundingClientRect();
                if (rect.width > 50) {
                    results.elements.push({
                        type: 'input',
                        placeholder: inputs[i].placeholder || '',
                        id: inputs[i].id,
                        className: inputs[i].className.slice(0, 60),
                        tag: inputs[i].tagName,
                        rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height}
                    });
                }
            }

            // 查找所有按钮
            var btns = document.querySelectorAll('button, a, div[role="button"]');
            for (var i = 0; i < btns.length; i++) {
                var text = btns[i].textContent.trim();
                var rect = btns[i].getBoundingClientRect();
                if (rect.width > 30 && rect.height > 20 && text.length > 0 && text.length < 30) {
                    results.elements.push({
                        type: 'button',
                        text: text,
                        id: btns[i].id,
                        className: btns[i].className.slice(0, 60),
                        tag: btns[i].tagName,
                        rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height}
                    });
                }
            }

            // 查找协议勾选框
            var checkboxes = document.querySelectorAll('input[type="checkbox"], .next-checkbox');
            for (var i = 0; i < checkboxes.length; i++) {
                var parent = checkboxes[i].parentElement;
                var parentText = parent ? parent.textContent.slice(0, 80) : '';
                results.elements.push({
                    type: 'checkbox',
                    text: parentText,
                    checked: checkboxes[i].checked,
                    tag: checkboxes[i].tagName
                });
            }

            return results;
        """)

        print(f"    当前登录模式: {login_elements['login_mode']}")
        print(f"\n    页面元素:")
        for el in login_elements['elements']:
            if el['type'] == 'login_tab':
                active = " [当前激活]" if el.get('active') else ""
                print(f"      标签: {el['text']}{active}")
            elif el['type'] == 'input':
                print(f"      输入框: placeholder='{el['placeholder']}' id='{el['id']}' class='{el['className'][:40]}'")
            elif el['type'] == 'button':
                print(f"      按钮: '{el['text']}' id='{el['id']}' class='{el['className'][:40]}' rect=({el['rect']['x']:.0f},{el['rect']['y']:.0f})")
            elif el['type'] == 'checkbox':
                checked = "已勾选" if el.get('checked') else "未勾选"
                print(f"      勾选框: {checked} - {el['text'][:50]}")

    finally:
        driver.quit()
        print("\n[INFO] 浏览器已关闭")

if __name__ == "__main__":
    main()
