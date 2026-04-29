# 淘宝采购助手 Skill

## 概述

通过Selenium自动化操作淘宝进行商品搜索、比价、选购和加购。

## 核心原则

1. **反检测优先**：必须使用反检测配置，避免触发滑块验证
2. **单任务单浏览器**：每个操作（搜索/爬取/加购）独立启动浏览器，完成后立即关闭
3. **间隔操作**：连续操作之间至少等待10-15秒，模拟人工浏览间隔
4. **用户数据持久化**：使用固定Chrome用户数据目录保持登录态
5. **清理Lock文件**：每次启动前必须清理 `~/.config/taobao-chrome/SingletonLock` `SingletonSocket` `SingletonCookie`

## 反检测配置

```python
chrome_options.add_argument("--disable-blink-features=AutomationControlled")
chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
chrome_options.add_experimental_option("useAutomationExtension", False)

# CDP注入移除webdriver标记
driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
    'source': 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
})
```

## 关键配置

- **Chrome用户数据目录**：`~/.config/taobao-chrome`
- **ChromeDriver路径**：`~/.wdm/drivers/chromedriver/linux64/146.0.7680.165/chromedriver-linux64/chromedriver`
- **登录手机号**：18238670997
- **验证码信号文件**：`/tmp/taobao_verification_code.txt`

## 店铺类型判断

**核心规则**：淘宝C店和天猫详情页结构完全不同，必须分别处理。

```python
def detect_shop_type(url):
    if "detail.tmall.com" in url:
        return "tmall"
    elif "item.taobao.com" in url:
        return "taobao"
    return "unknown"
```

## 已确认可用的功能

### 1. 查看购物车列表

```python
driver.get("https://cart.taobao.com/cart.htm")
time.sleep(8)

items = driver.execute_script("""
    var results = [];
    var seen = new Set();
    var containers = document.querySelectorAll('.trade-cart-shop-container');
    for (var i = 0; i < containers.length; i++) {
        var text = containers[i].textContent.trim();
        if (text.length > 10 && !seen.has(text.slice(0, 40))) {
            seen.add(text.slice(0, 40));
            results.push(text.slice(0, 60));
        }
    }
    return results;
""")
```

### 2. 删除购物车商品

**关键发现**：点击删除后会弹出确认对话框，需要二次确认。

```python
# 第一步：点击商品行内的删除按钮
driver.execute_script("""
    var containers = document.querySelectorAll('.trade-cart-shop-container');
    for (var i = 0; i < containers.length; i++) {
        if (containers[i].textContent.includes('关键词')) {
            var delBtns = containers[i].querySelectorAll('[class*="cartOperationItem"]');
            for (var j = 0; j < delBtns.length; j++) {
                if (delBtns[j].textContent.trim() === '删除') {
                    delBtns[j].click();
                    return 'clicked';
                }
            }
        }
    }
    return 'not_found';
""")

# 第二步：等待并点击确认弹窗中的"删除"按钮
time.sleep(2)
driver.execute_script("""
    var allBtns = document.querySelectorAll('button, a, div');
    for (var i = 0; i < allBtns.length; i++) {
        var rect = allBtns[i].getBoundingClientRect();
        if (allBtns[i].textContent.trim() === '删除' &&
            rect.y > 200 && rect.width > 40 && rect.height > 30) {
            allBtns[i].click();
            return 'confirmed';
        }
    }
    return 'no_dialog';
""")
```

### 3. 选择SKU规格

**关键DOM结构**：
- SKU容器：`.skuValueWrap--aEfxuhNr`
- SKU选项：`.valueItem--smR4pNt4`
- SKU文本：`.valueItemText--T7YrR8tO`

**过滤规则**：
- 排除纯数字、价格符号、促销标签
- 排除含"已售"、"秒杀价"、"券后价"等关键词的文本
- 排除商品标题（如包含"香橙派"、"Orange Pi"）
- 文本长度 3-60 字符

```python
# 通用SKU选择器（适用于淘宝C店和天猫）
selectors = [
    "[class*='valueItem']:not([class*='disabled'])",     # 天猫SKU选项
    "[class*='skuItem'] [class*='skuValueWrap']:not([class*='disabled'])",
    "[class*='sku'] li:not([class*='disabled'])",
    "[class*='tb-sku'] li:not([class*='disabled'])",
    "[class*='tm-sku'] li:not([class*='disabled'])",
    "[class*='Sku'] span:not([class*='img']):not([class*='disabled'])",
    "[class*='prop'] li:not([class*='disabled'])"
]
```

### 4. 天猫商品加购

**天猫特点**：有明确的"加入购物车"文字按钮；促销商品使用黄色购物车图标。

**策略优先级**：
1. **文字按钮**：`button` 标签，textContent === '加入购物车'
2. **黄色购物车图标按钮**：`[class*="btnItem"]`，包含 `jiarugouwuche` 或 `cart` 图标，位于页面右下区域
3. **领券购买旁兄弟按钮**：找到"领券购买"，点击其左侧的兄弟元素
4. **leftBtn class**：`[class*="leftBtn"]`

```python
# 天猫加购
result = add_to_cart_tmall(driver)
# 返回: 'tmall_text_button' | 'tmall_cart_icon_btnItem' | 'tmall_sibling_of_buy_X' | 'tmall_leftBtn' | 'not_found'
```

### 5. 淘宝C店商品加购

**淘宝C店特点**：按钮结构更复杂，常见class包括 `J_LinkAddCart`、`tb-btn-add`。

**策略优先级**：
1. **文字按钮**：`button` 标签，textContent === '加入购物车' 或 '加购'
2. **J_LinkAddCart**：`[class*="J_LinkAddCart"]` 或 `[class*="tb-btn-add"]`
3. **tb-action容器**：在 `[class*="tb-action"]` 或 `[class*="tm-clear"]` 容器内查找含"购物车"的按钮
4. **cart图标按钮**：`[class*="cart" i]` 或 `[class*="gouwuche" i]`
5. **通用策略**：找同时包含"加入"和"购物车"的按钮
6. **data-spm属性**：`[data-spm*="dc"]` 或 `[data-spm*="cart"]`

```python
# 淘宝C店加购
result = add_to_cart_taobao(driver)
# 返回: 'taobao_text_button' | 'taobao_J_LinkAddCart' | 'taobao_action_container' | 'taobao_cart_icon' | 'taobao_generic_cart' | 'taobao_spm_button' | 'not_found'
```

### 6. 搜索商品

- 访问 `https://s.taobao.com/search?q=关键词`
- **注意**：搜索页面可能触发登录验证弹窗
- 推广商品链接格式：`click.simba.taobao.com`，非直接商品链接
- 真实商品ID从 `detail.tmall.com/item.htm?id=数字` 提取

## 登录管理

### 检查登录状态
```python
def check_login_status(driver):
    driver.get("https://www.taobao.com")
    time.sleep(4)
    if "login" in driver.current_url.lower():
        return False
    if title == "登录":
        return False
    # 检查是否有登录弹窗
    ...
    return True
```

### 短信验证码登录
```python
def do_sms_login(driver):
    driver.get("https://login.taobao.com/member/login.jhtml")
    # 1. 点击"短信登录"标签
    # 2. 输入手机号 18238670997
    # 3. 点击"获取验证码"
    # 4. 等待用户将验证码写入 /tmp/taobao_verification_code.txt
    # 5. 输入验证码并点击登录
    # 6. 等待跳转验证
```

### 自动登录流程
```python
def ensure_login(driver):
    if check_login_status(driver):
        return True
    return do_sms_login(driver)
```

## 关键DOM Class参考

| 元素 | Class名称 | 适用店铺 |
|------|-----------|---------|
| 购物车商品容器 | `.trade-cart-shop-container` | 通用 |
| 删除按钮 | `.cartOperationItem--a7tKcvAI` | 通用 |
| SKU容器 | `.skuValueWrap--aEfxuhNr` | 天猫 |
| SKU选项 | `.valueItem--smR4pNt4` | 天猫 |
| SKU文本 | `.valueItemText--T7YrR8tO` | 天猫 |
| 加购图标按钮 | `.btnItem--NstK3Os1` | 天猫 |
| 淘宝加购按钮 | `.J_LinkAddCart` | 淘宝C店 |
| 淘宝按钮 | `.tb-btn-add` | 淘宝C店 |
| 操作容器 | `.tb-action` | 淘宝C店 |

## 完整加购流程

```
1. 确保登录状态（检查 → 如失效则短信登录）
2. 判断店铺类型（item.taobao.com = 淘宝C店, detail.tmall.com = 天猫）
3. 打开商品详情页（等待10秒）
4. 选择SKU规格（等待2秒）
5. 根据店铺类型执行对应加购策略（等待4秒）
6. 访问购物车验证商品是否存在
```

## 注意事项

- **不要批量爬取**：连续访问多个商品页面会触发验证
- **每次操作间隔至少10-15秒**（频繁操作间隔60秒以上）
- **关闭浏览器后再进行下一个操作**
- **滑块验证处理**：如果触发，等待用户手动处理
- **Chrome Lock文件**：每次启动前清理 `SingletonLock` `SingletonSocket` `SingletonCookie`
- **删除确认弹窗**：点击删除后需二次确认
- **促销商品加购**：注意黄色购物车图标按钮，不是文字按钮
- **淘宝C店 vs 天猫**：两者DOM结构完全不同，必须分别处理
