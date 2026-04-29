# 淘宝采购助手

通过 Selenium 自动化操作淘宝。

## 脚本说明

| 脚本 | 功能 |
|------|------|
| `manage_cart.py` | 购物车管理主脚本（查看/删除/加购） |
| `analyze_login_page.py` | 登录页面 DOM 分析工具 |
| `debug_cart_btn.py` | 加购按钮调试工具 |

## 关键设计

### 店铺类型分离

淘宝C店 (`item.taobao.com`) 和天猫 (`detail.tmall.com`) 的详情页 DOM 结构完全不同，因此加购逻辑需要分别处理：

- **天猫**: 文字"加入购物车"按钮 / 黄色购物车图标按钮
- **淘宝C店**: `J_LinkAddCart` / `tb-btn-add` / `tb-action` 容器

### 登录与验证码

脚本内置自动登录刷新机制：

1. **检测登录状态**：访问淘宝首页，检查是否被重定向到登录页
2. **短信验证码登录**：
   - 自动切换到短信登录模式
   - 自动勾选"已阅读并同意协议"（精确DOM定位 `.fm-agreement > input[type=checkbox]`）
   - 点击"获取验证码"按钮
   - **验证码接收方式**（两种）：
     - 写入文件：`echo '验证码' > /tmp/taobao_verification_code.txt`
     - 环境变量：`export TAOBAO_VERIFY_CODE='验证码'`
   - 自动输入验证码并点击登录

### 反检测配置

- 移除 `navigator.webdriver` 标记
- 使用固定 Chrome 用户数据目录保持登录态
- 模拟真实用户操作间隔
