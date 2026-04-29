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

### 反检测配置

- 移除 `navigator.webdriver` 标记
- 使用固定 Chrome 用户数据目录保持登录态
- 模拟真实用户操作间隔
