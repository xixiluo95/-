#!/usr/bin/env python3
"""淘宝购物车管理 - 支持淘宝C店和天猫分别处理"""
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

CHROME_USER_DATA = Path.home() / ".config" / "taobao-chrome"
PHONE_NUMBER = os.getenv("TAOBAO_PHONE", "18238670997")
VERIFY_CODE_FILE = Path("/tmp/taobao_verification_code.txt")

# 超时常量
PAGE_LOAD_TIMEOUT = 10
CART_LOAD_TIMEOUT = 8
LOGIN_WAIT_TIMEOUT = 120


def detect_shop_type(url):
    """根据URL判断店铺类型

    参数:
        url: 商品详情页URL

    返回:
        'tmall' | 'taobao' | 'unknown'
    """
    if "detail.tmall.com" in url:
        return "tmall"
    elif "item.taobao.com" in url:
        return "taobao"
    return "unknown"


def setup_driver():
    """配置并返回Chrome浏览器实例"""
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
    chrome_options.add_argument(
        "--user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
    chromedriver_path = "/home/xixil/.wdm/drivers/chromedriver/linux64/146.0.7680.165/chromedriver-linux64/chromedriver"
    service = Service(chromedriver_path)
    driver = webdriver.Chrome(service=service, options=chrome_options)
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
        },
    )
    return driver


def check_login_status(driver):
    """检查当前是否处于登录状态

    通过检查页面上是否存在"退出"链接或"我的淘宝"入口来判断。
    已登录状态下，淘宝首页会显示用户相关的导航入口。

    返回:
        True 已登录 / False 未登录或登录态失效
    """
    driver.get("https://www.taobao.com")
    time.sleep(4)
    current_url = driver.current_url
    title = driver.title
    print(f"[登录检查] URL: {current_url[:80]}")
    print(f"[登录检查] 标题: {title}")

    if "login" in current_url.lower():
        return False
    if title == "登录":
        return False

    # 核心判断：检查页面上是否有"退出"或"我的淘宝"等已登录标志
    is_logged_in = driver.execute_script("""
        // 检查是否有"退出"链接（已登录状态的明确标志）
        var logoutLinks = document.querySelectorAll('a, span, div');
        for (var i = 0; i < logoutLinks.length; i++) {
            var text = logoutLinks[i].textContent.trim();
            if (text === '退出' || text === '退出登录' || text === '注销') {
                return true;
            }
        }
        // 检查是否有"我的淘宝"入口且不是登录引导
        var myTaobao = document.querySelectorAll('a');
        for (var i = 0; i < myTaobao.length; i++) {
            var text = myTaobao[i].textContent.trim();
            var href = myTaobao[i].getAttribute('href') || '';
            if (text === '我的淘宝' && !href.includes('login')) {
                return true;
            }
        }
        // 检查是否有88VIP标识（已登录用户特征）
        var pageText = document.body.textContent;
        if (pageText.includes('88VIP') && pageText.includes('我的淘宝')) {
            return true;
        }
        return false;
    """)
    return is_logged_in


def do_sms_login(driver):
    """执行短信验证码登录流程

    基于实际DOM观察:
        - 页面加载后可直接是短信登录模式
        - 协议勾选框: INPUT元素，父文本包含"已阅读并同意以下协议"
        - 获取验证码按钮: A元素，class='send-btn-link'
        - 登录按钮: BUTTON元素，文本为"登录"

    流程:
        1. 访问登录页
        2. 如需要，切换到短信登录
        3. 输入手机号
        4. 勾选同意协议（精确定位）
        5. 点击获取验证码
        6. 等待用户将验证码写入文件
        7. 再次确认协议已勾选
        8. 输入验证码并点击登录
    """
    print("[登录] 开始短信验证码登录...")
    driver.get("https://login.taobao.com/member/login.jhtml")
    time.sleep(5)

    # 如果已经登录，访问登录页会被重定向到 my.taobao.com 或 i.taobao.com
    current_url = driver.current_url
    if "my.taobao.com" in current_url or "i.taobao.com" in current_url:
        print(f"[登录] 检测到已登录，当前URL: {current_url[:60]}")
        return True

    # 调试截图
    debug_ss = "/home/xixil/项目文件/AI个性电台/taobao-procurement/output/debug_login_start.png"
    driver.save_screenshot(debug_ss)
    print(f"[登录] 调试截图: {debug_ss}")

    # 检查当前是否已经是短信登录模式
    is_sms_mode = driver.execute_script("""
        return document.getElementById('fm-sms-login-id') !== null;
    """)

    if not is_sms_mode:
        # 点击"短信登录"标签
        driver.execute_script("""
            var tabs = document.querySelectorAll('a, span, div');
            for (var i = 0; i < tabs.length; i++) {
                if (tabs[i].textContent.trim() === '短信登录') {
                    tabs[i].click();
                    return 'clicked_sms_tab';
                }
            }
            return 'already_sms_or_not_found';
        """)
        time.sleep(2)

    # 步骤1: 输入手机号（使用精确ID）
    print("[登录] 步骤1: 输入手机号...")
    phone_input = driver.execute_script("""
        var input = document.getElementById('fm-sms-login-id');
        if (input) {
            input.value = '%s';
            input.dispatchEvent(new Event('input', {bubbles: true}));
            input.dispatchEvent(new Event('change', {bubbles: true}));
            input.dispatchEvent(new Event('blur', {bubbles: true}));
            return 'phone_filled_by_id';
        }
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            var placeholder = inputs[i].placeholder || '';
            if (placeholder.includes('手机号')) {
                inputs[i].value = '%s';
                inputs[i].dispatchEvent(new Event('input', {bubbles: true}));
                inputs[i].dispatchEvent(new Event('change', {bubbles: true}));
                return 'phone_filled_by_placeholder';
            }
        }
        return 'not_found';
    """ % (PHONE_NUMBER, PHONE_NUMBER))
    print(f"[登录] 手机号输入: {phone_input}")
    time.sleep(1)

    # 步骤2: 勾选同意协议（精确定位，基于实际DOM观察）
    # DOM结构: DIV.fm-agreement > INPUT[type=checkbox] + LABEL.fm-agreement-text > SPAN
    print("[登录] 步骤2: 勾选同意协议...")
    agree_result = driver.execute_script("""
        // 策略A: 精确class选择器（从DOM分析得到）
        var agreementDiv = document.querySelector('.fm-agreement');
        if (agreementDiv) {
            var checkbox = agreementDiv.querySelector('input[type="checkbox"]');
            if (checkbox) {
                checkbox.checked = true;
                checkbox.dispatchEvent(new Event('change', {bubbles: true}));
                return 'checked_agreement_div_checkbox';
            }
        }

        // 策略B: 直接查找checkbox，通过父元素文本确认
        var checkboxes = document.querySelectorAll('input[type="checkbox"]');
        for (var i = 0; i < checkboxes.length; i++) {
            var parent = checkboxes[i].closest('.fm-agreement, div, label');
            var parentText = parent ? parent.textContent : '';
            if (parentText.includes('已阅读并同意') || parentText.includes('协议')) {
                checkboxes[i].checked = true;
                checkboxes[i].dispatchEvent(new Event('change', {bubbles: true}));
                return 'checked_checkbox_by_text';
            }
        }

        // 策略C: 通过坐标区域查找（y=560-580区域的小checkbox）
        var allInputs = document.querySelectorAll('input');
        for (var i = 0; i < allInputs.length; i++) {
            var rect = allInputs[i].getBoundingClientRect();
            if (rect.y > 550 && rect.y < 590 && rect.width < 30 && rect.height < 30) {
                allInputs[i].checked = true;
                allInputs[i].dispatchEvent(new Event('change', {bubbles: true}));
                return 'checked_by_position';
            }
        }

        return 'not_found';
    """)
    print(f"[登录] 协议勾选: {agree_result}")
    time.sleep(1)

    # 步骤3: 点击获取验证码
    print("[登录] 步骤3: 点击获取验证码...")
    send_btn = driver.execute_script("""
        // 策略A: 精确class（从实际观察得到）
        var sendBtn = document.querySelector('.send-btn-link');
        if (sendBtn) {
            sendBtn.click();
            return 'clicked_send_by_link_class';
        }

        // 策略B: 父容器内的send-btn
        var sendBtn2 = document.querySelector('.send-btn');
        if (sendBtn2) {
            sendBtn2.click();
            return 'clicked_send_by_div_class';
        }

        // 策略C: 通过文本精确匹配
        var allEls = document.querySelectorAll('button, a, span, div');
        for (var i = 0; i < allEls.length; i++) {
            var text = allEls[i].textContent.trim();
            if (text === '获取验证码') {
                allEls[i].click();
                return 'clicked_send_exact';
            }
        }

        return 'not_found';
    """)
    print(f"[登录] 获取验证码: {send_btn}")

    # 步骤4: 等待用户输入验证码
    print(f"[登录] 步骤4: 等待验证码...")
    print(f"    验证码已发送到 {PHONE_NUMBER}")
    print(f"    请查看手机短信，然后输入验证码")
    print(f"    支持的方式:")
    print(f"        1. 在此对话中直接回复: echo '验证码' > {VERIFY_CODE_FILE}")
    print(f"        2. 设置环境变量: export TAOBAO_VERIFY_CODE='验证码'")

    max_wait = 300
    waited = 0
    code = None
    while waited < max_wait:
        # 方式1: 从文件读取
        if VERIFY_CODE_FILE.exists():
            code = VERIFY_CODE_FILE.read_text().strip()
            if code and len(code) >= 4:
                print(f"[登录] 从文件检测到验证码")
                break
        # 方式2: 从环境变量读取
        code = os.getenv("TAOBAO_VERIFY_CODE", "").strip()
        if code and len(code) >= 4:
            print(f"[登录] 从环境变量检测到验证码")
            break
        time.sleep(2)
        waited += 2
        if waited % 10 == 0:
            print(f"[登录] 已等待 {waited} 秒，请查看手机短信...")
    else:
        print("[登录] 超时：未检测到验证码")
        return False

    print(f"[登录] 验证码: {code}")

    # 步骤5: 输入验证码
    print("[登录] 步骤5: 输入验证码...")
    code_result = driver.execute_script("""
        var input = document.getElementById('fm-smscode');
        if (input) {
            input.value = '%s';
            input.dispatchEvent(new Event('input', {bubbles: true}));
            input.dispatchEvent(new Event('change', {bubbles: true}));
            return 'code_filled_by_id';
        }
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            var placeholder = inputs[i].placeholder || '';
            if (placeholder.includes('验证码')) {
                inputs[i].value = '%s';
                inputs[i].dispatchEvent(new Event('input', {bubbles: true}));
                inputs[i].dispatchEvent(new Event('change', {bubbles: true}));
                return 'code_filled_by_placeholder';
            }
        }
        return 'not_found';
    """ % (code, code))
    print(f"[登录] 验证码输入: {code_result}")
    time.sleep(1)

    # 步骤6: 再次确认协议已勾选，然后点击登录
    print("[登录] 步骤6: 确认协议并点击登录...")
    login_result = driver.execute_script("""
        // 先确保协议checkbox已勾选（使用精确class选择器）
        var agreementDiv = document.querySelector('.fm-agreement');
        if (agreementDiv) {
            var checkbox = agreementDiv.querySelector('input[type="checkbox"]');
            if (checkbox && !checkbox.checked) {
                checkbox.checked = true;
                checkbox.dispatchEvent(new Event('change', {bubbles: true}));
            }
        }
        // 兜底：检查所有checkbox
        var checkboxes = document.querySelectorAll('input[type="checkbox"]');
        for (var i = 0; i < checkboxes.length; i++) {
            if (!checkboxes[i].checked) {
                checkboxes[i].checked = true;
                checkboxes[i].dispatchEvent(new Event('change', {bubbles: true}));
            }
        }

        // 点击登录按钮（文本为"登录"的可见BUTTON）
        var btns = document.querySelectorAll('button');
        for (var i = 0; i < btns.length; i++) {
            if (btns[i].textContent.trim() === '登录' && btns[i].offsetParent !== null) {
                btns[i].click();
                return 'clicked_login_by_text';
            }
        }

        // 备用：通过type="submit"
        var submitBtns = document.querySelectorAll('button[type="submit"]');
        for (var i = 0; i < submitBtns.length; i++) {
            if (submitBtns[i].offsetParent !== null) {
                submitBtns[i].click();
                return 'clicked_login_by_submit';
            }
        }

        return 'not_found';
    """)
    print(f"[登录] 点击登录: {login_result}")

    print("[登录] 已提交登录，等待跳转...")
    time.sleep(8)

    # 清理验证码文件
    VERIFY_CODE_FILE.unlink(missing_ok=True)

    # 步骤7: 处理"确认登录"二次确认页面
    print("[登录] 步骤7: 检查是否需要二次确认...")
    confirm_result = driver.execute_script("""
        // 检测"确认登录"页面
        var titleEl = document.querySelector('h2, .title, .login-title');
        var pageText = document.body.textContent;
        if (pageText.includes('确认登录') || (titleEl && titleEl.textContent.includes('确认登录'))) {
            // 查找"快速进入"按钮
            var btns = document.querySelectorAll('button, a');
            for (var i = 0; i < btns.length; i++) {
                if (btns[i].textContent.trim() === '快速进入') {
                    btns[i].click();
                    return 'clicked_confirm_login';
                }
            }
            return 'confirm_page_found_but_no_button';
        }
        return 'no_confirm_page';
    """)
    print(f"[登录] 二次确认: {confirm_result}")
    if confirm_result == 'clicked_confirm_login':
        time.sleep(5)

    # 验证登录结果
    current_url = driver.current_url
    if "login" in current_url.lower():
        print(f"[登录] 失败，仍在登录页")
        return False
    print(f"[登录] 成功！当前URL: {current_url[:60]}")
    return True


def ensure_login(driver):
    """确保已登录，如果未登录则执行登录流程"""
    if check_login_status(driver):
        print("[登录] 状态正常")
        return True

    print("[登录] 状态失效，需要重新登录")
    return do_sms_login(driver)


def get_cart_count(driver):
    """获取购物车商品数量"""
    try:
        return driver.execute_script("""
            var selectors = ['.site-nav-cart .num', '#J_MiniCartNum', '.cart-num'];
            for (var i = 0; i < selectors.length; i++) {
                var el = document.querySelector(selectors[i]);
                if (el) {
                    var n = parseInt(el.textContent.trim());
                    if (!isNaN(n)) return n;
                }
            }
            return -1;
        """)
    except Exception:
        return -1


def delete_item_by_keyword(driver, keyword):
    """删除包含关键词的商品"""
    result = driver.execute_script(
        f"""
        var keyword = '{keyword}'.toLowerCase();

        var containers = document.querySelectorAll('.trade-cart-shop-container');
        for (var i = 0; i < containers.length; i++) {{
            var containerText = containers[i].textContent.trim();
            if (containerText.toLowerCase().includes(keyword)) {{
                var delBtns = containers[i].querySelectorAll('[class*="cartOperationItem"]');
                for (var j = 0; j < delBtns.length; j++) {{
                    if (delBtns[j].textContent.trim() === '删除') {{
                        delBtns[j].click();
                        return 'clicked_' + containerText.slice(0, 40);
                    }}
                }}
                var allEls = containers[i].querySelectorAll('a, span, button, div');
                for (var j = 0; j < allEls.length; j++) {{
                    if (allEls[j].textContent.trim() === '删除') {{
                        allEls[j].click();
                        return 'clicked_backup_' + containerText.slice(0, 40);
                    }}
                }}
            }}
        }}

        return 'not_found';
    """
    )

    if result.startswith("clicked"):
        time.sleep(2)
        confirm_result = driver.execute_script("""
            var dialogs = document.querySelectorAll('[class*="dialog"], [class*="modal"], [class*="overlay"]');
            for (var i = 0; i < dialogs.length; i++) {
                var btns = dialogs[i].querySelectorAll('button, a, div');
                for (var j = 0; j < btns.length; j++) {
                    if (btns[j].textContent.trim() === '删除' && btns[j].offsetParent !== null) {
                        btns[j].click();
                        return 'confirmed';
                    }
                }
            }
            var allBtns = document.querySelectorAll('button, a, div');
            for (var i = 0; i < allBtns.length; i++) {
                var rect = allBtns[i].getBoundingClientRect();
                if (allBtns[i].textContent.trim() === '删除' && rect.y > 200 && rect.width > 40 && rect.height > 30) {
                    allBtns[i].click();
                    return 'confirmed_backup';
                }
            }
            return 'no_confirm_dialog';
        """)
        return result + "_" + confirm_result

    return result


def change_quantity(driver, keyword, new_qty):
    """修改商品数量"""
    result = driver.execute_script(
        f"""
        var rows = document.querySelectorAll('[class*="item"]');
        for (var i = 0; i < rows.length; i++) {{
            var titleEl = rows[i].querySelector('[class*="title"], a');
            if (titleEl && titleEl.textContent.includes('{keyword}')) {{
                var input = rows[i].querySelector('input[type="text"], input[type="number"]');
                if (input) {{
                    input.value = '{new_qty}';
                    input.dispatchEvent(new Event('change', {{bubbles: true}}));
                    return 'changed_' + titleEl.textContent.trim().slice(0, 30) + '_to_{new_qty}';
                }}
            }}
        }}
        return 'not_found';
    """
    )
    return result


def select_sku(driver, keyword=None):
    """选择SKU规格

    通用SKU选择器，适用于淘宝C店和天猫
    """
    return driver.execute_script(
        f"""
        var keyword = '{keyword or ""}';
        function isValidSku(text) {{
            if (!text || text.length < 3 || text.length > 60) return false;
            if (/^\\d+(\\.\\d+)?$/.test(text)) return false;
            var badWords = ['秒杀价', '券后价', '活动价', '超级立减', '限时', '优惠券', '包邮', '万人购买', '百人购买', '有货', '起', '切换大图模式', '已售'];
            for (var b = 0; b < badWords.length; b++) {{
                if (text.includes(badWords[b])) return false;
            }}
            if (/^[￥¥$€\\d\\.\\-\\/]+$/.test(text)) return false;
            if (text.includes('香橙派') || text.includes('Orange Pi')) return false;
            if (/^(已售|售)\\s*\\d+/.test(text)) return false;
            return true;
        }}

        var selectors = [
            "[class*='valueItem']:not([class*='disabled'])",
            "[class*='skuItem'] [class*='skuValueWrap']:not([class*='disabled'])",
            "[class*='skuValueWrap'] > div:not([class*='disabled'])",
            "[class*='skuItem'] > div:not([class*='disabled'])",
            "[class*='sku'] li:not([class*='disabled'])",
            "[class*='tb-sku'] li:not([class*='disabled'])",
            "[class*='tm-sku'] li:not([class*='disabled'])",
            "[class*='Sku'] span:not([class*='img']):not([class*='disabled'])",
            "[class*='prop'] li:not([class*='disabled'])"
        ];

        var candidates = [];
        for (var s = 0; s < selectors.length; s++) {{
            var elems = document.querySelectorAll(selectors[s]);
            for (var i = 0; i < elems.length; i++) {{
                var text = elems[i].textContent.trim();
                if (isValidSku(text)) {{
                    candidates.push({{el: elems[i], text: text}});
                }}
            }}
        }}

        if (candidates.length === 0) return null;

        if (keyword) {{
            for (var i = 0; i < candidates.length; i++) {{
                if (candidates[i].text.includes(keyword)) {{
                    candidates[i].el.click();
                    return candidates[i].text;
                }}
            }}
        }}

        for (var i = 0; i < candidates.length; i++) {{
            var cls = candidates[i].el.className || '';
            if (!cls.includes('selected')) {{
                candidates[i].el.click();
                return candidates[i].text;
            }}
        }}

        candidates[0].el.click();
        return candidates[0].text;
    """
    )


def add_to_cart_tmall(driver):
    """天猫商品加购逻辑

    天猫详情页特点:
        - 有明确的"加入购物车"文字按钮
        - 促销商品使用黄色购物车图标(class包含btnItem)
        - 按钮通常在页面右下区域
    """
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.55);")
    time.sleep(1)

    return driver.execute_script("""
        // 策略1: 文字"加入购物车"BUTTON
        var btns = document.querySelectorAll('button');
        for (var i = 0; i < btns.length; i++) {
            if (btns[i].textContent.trim() === '加入购物车' && btns[i].offsetParent !== null) {
                btns[i].click();
                return 'tmall_text_button';
            }
        }

        // 策略2: 黄色小购物车图标按钮（促销商品）
        var btnItems = document.querySelectorAll('[class*="btnItem"]');
        for (var i = 0; i < btnItems.length; i++) {
            var html = btnItems[i].innerHTML || '';
            var rect = btnItems[i].getBoundingClientRect();
            if (rect.x > 750 && rect.y > 650 && rect.width < 150 && rect.height > 30) {
                if (html.includes('jiarugouwuche') || html.includes('cart') || html.includes('购物车')) {
                    btnItems[i].click();
                    return 'tmall_cart_icon_btnItem';
                }
            }
        }

        // 策略3: 领券购买的左侧兄弟元素
        var allDivs = document.querySelectorAll('div, button, a');
        for (var i = 0; i < allDivs.length; i++) {
            if (allDivs[i].textContent.trim() === '领券购买') {
                var parent = allDivs[i].parentElement;
                if (parent) {
                    var children = parent.children;
                    for (var j = 0; j < children.length; j++) {
                        if (children[j] !== allDivs[i] && children[j].offsetParent !== null) {
                            var childRect = children[j].getBoundingClientRect();
                            if (childRect.width > 50 && childRect.height > 30) {
                                children[j].click();
                                return 'tmall_sibling_of_buy_' + j;
                            }
                        }
                    }
                }
            }
        }

        // 策略4: leftBtn class
        var leftBtns = document.querySelectorAll('[class*="leftBtn"]');
        for (var i = 0; i < leftBtns.length; i++) {
            var rect = leftBtns[i].getBoundingClientRect();
            if (rect.width > 80 && rect.height > 30 && rect.y > 500) {
                leftBtns[i].click();
                return 'tmall_leftBtn';
            }
        }

        return 'not_found';
    """)


def add_to_cart_taobao(driver):
    """淘宝C店商品加购逻辑

    淘宝C店详情页特点:
        - 按钮可能在class包含 J_LinkAddCart / tb-btn-add 的元素中
        - 有"立即购买"和"加入购物车"两个主要按钮
        - 按钮可能在class包含 tb-action / tm-clear 的容器中
        - 也可能使用SVG图标按钮
    """
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.55);")
    time.sleep(1)

    return driver.execute_script("""
        // 策略1: 文字"加入购物车"BUTTON（最可靠）
        var btns = document.querySelectorAll('button');
        for (var i = 0; i < btns.length; i++) {
            var text = btns[i].textContent.trim();
            if ((text === '加入购物车' || text === '加购') && btns[i].offsetParent !== null) {
                btns[i].click();
                return 'taobao_text_button';
            }
        }

        // 策略2: class包含 J_LinkAddCart（淘宝经典加购按钮）
        var addCartBtns = document.querySelectorAll('[class*="J_LinkAddCart"], [class*="tb-btn-add"]');
        for (var i = 0; i < addCartBtns.length; i++) {
            var rect = addCartBtns[i].getBoundingClientRect();
            if (rect.width > 60 && rect.height > 25 && rect.y > 400) {
                addCartBtns[i].click();
                return 'taobao_J_LinkAddCart';
            }
        }

        // 策略3: 在tb-action容器中找按钮
        var actionContainers = document.querySelectorAll('[class*="tb-action"], [class*="tm-clear"]');
        for (var i = 0; i < actionContainers.length; i++) {
            var children = actionContainers[i].querySelectorAll('a, button, div');
            for (var j = 0; j < children.length; j++) {
                var text = children[j].textContent.trim();
                var rect = children[j].getBoundingClientRect();
                if ((text.includes('购物车') || text.includes('加购'))
                    && rect.width > 60 && rect.height > 25) {
                    children[j].click();
                    return 'taobao_action_container';
                }
            }
        }

        // 策略4: 查找class包含cart的按钮（图标按钮）
        var cartBtns = document.querySelectorAll('[class*="cart" i], [class*="gouwuche" i]');
        for (var i = 0; i < cartBtns.length; i++) {
            var rect = cartBtns[i].getBoundingClientRect();
            if (rect.width > 40 && rect.height > 30 && rect.y > 400 && rect.x > 300) {
                cartBtns[i].click();
                return 'taobao_cart_icon';
            }
        }

        // 策略5: 通用策略 - 找同时包含"加入"和"购物车"的按钮
        var allEls = document.querySelectorAll('a, button, div, span');
        for (var i = 0; i < allEls.length; i++) {
            var text = allEls[i].textContent.trim();
            if (text.includes('加入') && text.includes('购物车')
                && text.length < 20 && allEls[i].offsetParent !== null) {
                var rect = allEls[i].getBoundingClientRect();
                if (rect.width > 60 && rect.height > 25 && rect.y > 400) {
                    allEls[i].click();
                    return 'taobao_generic_cart';
                }
            }
        }

        // 策略6: 通过data-spm属性定位
        var spmEls = document.querySelectorAll('[data-spm*="dc"], [data-spm*="cart"]');
        for (var i = 0; i < spmEls.length; i++) {
            var rect = spmEls[i].getBoundingClientRect();
            if (rect.width > 60 && rect.height > 25 && rect.y > 400) {
                spmEls[i].click();
                return 'taobao_spm_button';
            }
        }

        return 'not_found';
    """)


def add_to_cart(driver, shop_type):
    """根据店铺类型调用对应的加购逻辑

    参数:
        driver: Selenium WebDriver实例
        shop_type: 'tmall' 或 'taobao'

    返回:
        操作结果标识字符串
    """
    if shop_type == "tmall":
        return add_to_cart_tmall(driver)
    elif shop_type == "taobao":
        return add_to_cart_taobao(driver)
    else:
        # 未知类型，先尝试天猫逻辑，再尝试淘宝逻辑
        result = add_to_cart_tmall(driver)
        if result != "not_found":
            return result
        return add_to_cart_taobao(driver)


def list_cart(driver):
    """列出购物车商品"""
    driver.get("https://cart.taobao.com/cart.htm")
    time.sleep(8)
    items = driver.execute_script("""
        var results = [];
        var seen = new Set();
        var rows = document.querySelectorAll('[class*="item"]');
        for (var i = 0; i < rows.length; i++) {
            var titleEl = rows[i].querySelector('[class*="title"], a');
            var qtyEl = rows[i].querySelector('input');
            var priceEl = rows[i].querySelector('[class*="price"]');
            if (titleEl) {
                var title = titleEl.textContent.trim().slice(0, 60);
                if (!seen.has(title)) {
                    seen.add(title);
                    results.push({
                        title: title,
                        qty: qtyEl ? qtyEl.value : '?',
                        price: priceEl ? priceEl.textContent.trim().slice(0, 20) : ''
                    });
                }
            }
        }
        return results;
    """)
    print(f"购物车商品 ({len(items)} 个):")
    for i, item in enumerate(items, 1):
        print(f"{i}. {item['title']} x{item['qty']} {item['price']}")
    return items


def add_item_to_cart(driver, url, sku=None):
    """添加单个商品到购物车

    完整流程:
        1. 判断店铺类型
        2. 访问商品详情页
        3. 选择SKU
        4. 根据店铺类型执行加购
        5. 验证结果
    """
    shop_type = detect_shop_type(url)
    print(f"[INFO] 店铺类型: {shop_type}")

    driver.get(url)
    time.sleep(10)

    title = driver.title
    print(f"[INFO] 标题: {title[:60]}")

    if "验证" in title or "登录" in title or "login" in driver.current_url.lower():
        print("[ERROR] 触发验证或需要登录")
        return False

    product_name = title.split("-")[0].strip()[:20] if "-" in title else title[:20]

    clicked = select_sku(driver, sku)
    if clicked and len(clicked) < 30:
        print(f"[INFO] 选择SKU: {clicked}")
        time.sleep(2)
    elif clicked:
        print(f"[INFO] SKU选择返回过长文本，跳过: {clicked[:30]}")

    result = add_to_cart(driver, shop_type)
    print(f"[INFO] 加购结果: {result}")

    if result != "not_found":
        time.sleep(6)
        return True
    else:
        print("[ERROR] 未找到加购按钮")
        return False


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "list"

    driver = setup_driver()
    try:
        # 所有操作前确保登录
        if not ensure_login(driver):
            print("[ERROR] 登录失败，无法继续操作")
            return

        if action == "list":
            list_cart(driver)

        elif action == "delete_fan":
            driver.get("https://cart.taobao.com/cart.htm")
            time.sleep(8)
            result = delete_item_by_keyword(driver, "Orange pi 5")
            print(f"[INFO] 删除散热片: {result}")
            time.sleep(3)

        elif action == "delete_samsung":
            driver.get("https://cart.taobao.com/cart.htm")
            time.sleep(8)
            result = delete_item_by_keyword(driver, "三星")
            print(f"[INFO] 删除三星TF卡: {result}")
            time.sleep(3)

        elif action == "fix_fan_qty":
            driver.get("https://cart.taobao.com/cart.htm")
            time.sleep(8)
            result = change_quantity(driver, "Orange pi 5", "1")
            print(f"[INFO] 修改散热片数量: {result}")
            time.sleep(3)

        elif action == "add_item":
            if len(sys.argv) < 3:
                print("Usage: python3 manage_cart.py add_item <URL> [SKU]")
                return
            url = sys.argv[2]
            sku = sys.argv[3] if len(sys.argv) > 3 else None

            success = add_item_to_cart(driver, url, sku)

            if success:
                # 访问购物车验证
                driver.get("https://cart.taobao.com/cart.htm")
                time.sleep(6)
                items = driver.execute_script("""
                    var results = [];
                    var containers = document.querySelectorAll('.trade-cart-shop-container');
                    for (var i = 0; i < containers.length; i++) {
                        var text = containers[i].textContent.trim();
                        if (text.length > 10) {
                            results.push(text.slice(0, 60));
                        }
                    }
                    return results;
                """)
                print(f"\n[SUCCESS] 加购操作完成")
                print(f"[INFO] 购物车当前 {len(items)} 个商品")
            else:
                print("\n[ERROR] 加购失败")

        ss = "/home/xixil/项目文件/AI个性电台/taobao-procurement/output/cart_manage.png"
        Path(ss).parent.mkdir(parents=True, exist_ok=True)
        driver.save_screenshot(ss)
        print(f"[INFO] 截图: {ss}")

    finally:
        driver.quit()
        print("[INFO] 浏览器已关闭")


if __name__ == "__main__":
    main()
