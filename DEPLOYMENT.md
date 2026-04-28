# Kronos Crypto Research Lab 部署说明

这个项目可以部署到云服务器，然后通过固定 URL 访问。推荐方式是：

1. `gunicorn` 运行 Flask 应用。
2. `systemd` 负责守护进程和开机自启。
3. `Nginx` 负责域名转发和后续 HTTPS。
4. 设置 `KRONOS_LAB_USERNAME` 和 `KRONOS_LAB_PASSWORD`，避免页面裸露在公网。

## 服务器建议

- Python 3.12
- 2 CPU / 4 GB 内存起步
- 如果使用 `kronos-base`，建议 8 GB 内存以上
- 首次运行会下载 Hugging Face 模型权重，服务器需要能访问 Hugging Face

## 方式一：systemd + Nginx

### 1. 上传项目

假设项目部署到服务器的 `/opt/kronos-lab`：

```bash
sudo mkdir -p /opt/kronos-lab
sudo chown -R "$USER":"$USER" /opt/kronos-lab
rsync -av --exclude '.venv-*' ./ /opt/kronos-lab/
cd /opt/kronos-lab
chmod +x start_server_kronos_lab.sh
```

如果你是从 Git 仓库克隆到服务器，请同时拉取 `Kronos` 子模块：

```bash
git clone --recurse-submodules <your-repo-url> /opt/kronos-lab
cd /opt/kronos-lab
git submodule update --init --recursive
chmod +x start_server_kronos_lab.sh
```

### 2. 先手动启动验证

```bash
KRONOS_LAB_USERNAME='your-user' \
KRONOS_LAB_PASSWORD='your-strong-password' \
HOST=127.0.0.1 \
PORT=7860 \
./start_server_kronos_lab.sh
```

另开一个终端验证：

```bash
curl http://127.0.0.1:7860/healthz
```

### 3. 安装 systemd 服务

```bash
sudo cp deploy/kronos-lab.service.example /etc/systemd/system/kronos-lab.service
sudo nano /etc/systemd/system/kronos-lab.service
sudo systemctl daemon-reload
sudo systemctl enable --now kronos-lab
sudo systemctl status kronos-lab
```

需要把 service 文件里的 `KRONOS_LAB_USERNAME` 和 `KRONOS_LAB_PASSWORD` 改成你自己的值。

### 4. 配置 Nginx 域名

```bash
sudo cp deploy/nginx-kronos-lab.conf.example /etc/nginx/sites-available/kronos-lab
sudo nano /etc/nginx/sites-available/kronos-lab
sudo ln -sf /etc/nginx/sites-available/kronos-lab /etc/nginx/sites-enabled/kronos-lab
sudo nginx -t
sudo systemctl reload nginx
```

把 `server_name your-domain.example.com;` 改成你的域名。DNS 里把域名 A 记录指向服务器公网 IP。

### 5. 配 HTTPS

如果服务器使用 Ubuntu/Debian，可以用 Certbot：

```bash
sudo apt-get update
sudo apt-get install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.example.com
```

## 方式二：Docker Compose

```bash
export KRONOS_LAB_USERNAME='your-user'
export KRONOS_LAB_PASSWORD='your-strong-password'
docker compose up -d --build
```

然后访问：

```text
http://your-server-ip:7860
```

生产环境建议仍然在前面加 Nginx 和 HTTPS。

## 常用命令

```bash
sudo systemctl restart kronos-lab
sudo journalctl -u kronos-lab -f
curl http://127.0.0.1:7860/healthz
```

## 安全提醒

这个应用会运行模型推理并访问交易所行情接口。公开部署时请至少做三件事：

1. 开启 `KRONOS_LAB_USERNAME` 和 `KRONOS_LAB_PASSWORD`。
2. 使用 HTTPS。
3. 不要在页面或环境变量里放交易所实盘 API Key。当前版本只读行情，不需要交易权限。
