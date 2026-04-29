#!/usr/bin/env python3
"""调试：分析淘宝C店商品详情页的加购按钮结构"""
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
        url = "https://item.taobao.com/item.htm?id=899071670604"
        print(f"[访问] {url}")
        driver.get(url)
        time.sleep(12)

        print(f"[标题] {driver.title}")
        print(f"[URL] {driver.current_url[:100]}")

        # 截图
        ss = "/home/xixil/项目文件/AI个性电台/taobao-procurement/output/debug_item_page.png"
        Path(ss).parent.mkdir(parents=True, exist_ok=True)
        driver.save_screenshot(ss)
        print(f"[截图] {ss}")

        # 分析页面上的所有按钮
        print("\n[分析] 页面按钮结构:")
        buttons = driver.execute_script("""
            var results = [];

            // 1. 所有button元素
            var btns = document.querySelectorAll('button');
            for (var i = 0; i < btns.length; i++) {
                var rect = btns[i].getBoundingClientRect();
                results.push({
                    tag: 'button',
                    text: btns[i].textContent.trim(),
                    className: btns[i].className,
                    id: btns[i].id,
                    rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height},
                    visible: btns[i].offsetParent !== null
                });
            }

            // 2. 所有包含"购物车"文字的div/a
            var allEls = document.querySelectorAll('div, a, span');
            for (var i = 0; i < allEls.length; i++) {
                var text = allEls[i].textContent.trim();
                if (text.includes('购物车') || text.includes('加入') || text.includes('购买') || text.includes('立即')) {
                    var rect = allEls[i].getBoundingClientRect();
                    if (rect.width > 30 && rect.height > 20) {
                        results.push({
                            tag: allEls[i].tagName,
                            text: text.slice(0, 50),
                            className: allEls[i].className.slice(0, 80),
                            id: allEls[i].id,
                            rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height},
                            visible: allEls[i].offsetParent !== null
                        });
                    }
                }
            }

            // 3. 查找class包含cart/gouwuche/buy的元素
            var cartEls = document.querySelectorAll('[class*="cart" i], [class*="gouwuche" i], [class*="buy" i], [class*="J_"]');
            for (var i = 0; i < Math.min(cartEls.length, 20); i++) {
                var text = cartEls[i].textContent.trim();
                var rect = cartEls[i].getBoundingClientRect();
                if (rect.width > 30 && rect.height > 20) {
                    results.push({
                        tag: cartEls[i].tagName,
                        text: text.slice(0, 50),
                        className: cartEls[i].className.slice(0, 80),
                        id: cartEls[i].id,
                        rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height},
                        visible: cartEls[i].offsetParent !== null
                    });
                }
            }

            return results;
        """)

        for i, btn in enumerate(buttons[:30], 1):
            vis = "可见" if btn['visible'] else "隐藏"
            print(f"  {i}. [{btn['tag']}] {btn['text'][:30]:<30} | class={btn['className'][:40]:<40} | rect=({btn['rect']['x']:.0f},{btn['rect']['y']:.0f},{btn['rect']['w']:.0f}x{btn['rect']['h']:.0f}) | {vis}")

        # 尝试滚动到购买区域
        print("\n[滚动] 滚动到购买按钮区域...")
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.55);")
        time.sleep(1)
        ss2 = "/home/xixil/项目文件/AI个性电台/taobao-procurement/output/debug_item_scrolled.png"
        driver.save_screenshot(ss2)
        print(f"[截图] {ss2}")

        # 再次分析
        print("\n[分析] 滚动后按钮结构:")
        buttons2 = driver.execute_script("""
            var results = [];
            var allEls = document.querySelectorAll('button, div, a, span');
            for (var i = 0; i < allEls.length; i++) {
                var text = allEls[i].textContent.trim();
                var rect = allEls[i].getBoundingClientRect();
                if ((text.includes('购物车') || text.includes('加入') || text === '购买' || text.includes('立即'))
                    && rect.width > 40 && rect.height > 25) {
                    results.push({
                        tag: allEls[i].tagName,
                        text: text.slice(0, 50),
                        className: allEls[i].className.slice(0, 80),
                        id: allEls[i].id,
                        rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height},
                        visible: allEls[i].offsetParent !== null
                    });
                }
            }
            return results;
        """)
        for i, btn in enumerate(buttons2, 1):
            vis = "可见" if btn['visible'] else "隐藏"
            print(f"  {i}. [{btn['tag']}] {btn['text']:<30} | class={btn['className'][:40]:<40} | rect=({btn['rect']['x']:.0f},{btn['rect']['y']:.0f}) | {vis}")

    finally:
        driver.quit()
        print("\n[INFO] 浏览器已关闭")

if __name__ == "__main__":
    main()
