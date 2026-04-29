# 管家机器人

一个智能生活助手，帮助用户自动化处理日常事务。

## 模块列表

### 1. 淘宝采购助手 (taobao-procurement)

通过 Selenium 自动化操作淘宝进行商品搜索、比价、选购和加购。

**功能:**
- 购物车管理（查看、删除、修改数量）
- 商品搜索与浏览
- SKU 规格选择
- 自动加购（支持淘宝C店和天猫分别处理）
- 短信验证码自动登录

**技术栈:**
- Python 3.12
- Selenium WebDriver
- Chrome/Chromium 浏览器自动化

## 使用方式

```bash
cd taobao-procurement/scripts
python3 manage_cart.py list          # 查看购物车
python3 manage_cart.py add_item <URL> [SKU]  # 加购商品
```

## 项目结构

```
管家机器人/
├── taobao-procurement/     # 淘宝采购模块
│   ├── scripts/            # Python 脚本
│   ├── data/               # 数据文件
│   ├── logs/               # 日志文件
│   └── output/             # 输出文件（截图等）
└── README.md
```
