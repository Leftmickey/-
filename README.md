# 網路卡 AV over IP 裝置探索器

Windows 11 用的 Python 視窗程式：選擇本機網路卡、搜尋該網卡所在區網的裝置，並顯示一般屬性與 **AV over IP** 屬性。

## 功能

- 列出本機網路卡（名稱、IPv4、子網、MAC、連線狀態、速度）
- 對選定網卡搜尋裝置：
  - **Ping／ARP**：找出同一子網的主機
  - **mDNS／Bonjour**：Dante、NDI、Ravenna、NMOS、RTSP、ONVIF、Q-SYS、AirPlay…
  - **SSDP／UPnP**：媒體裝置、部分網路攝影機
  - **WS-Discovery**：ONVIF 攝影機
  - **SAP**：AES67／Ravenna 工作階段公告與 SDP
- 顯示裝置屬性：IP、MAC、主機名稱、OUI 廠商、連線速度、探索來源、AV 相關埠
- 顯示 AV over IP 屬性：協定、角色、串流、編碼、取樣率、聲道、群播位址、PTP、NMOS IS-04
- 視窗頂部可調字體大小（A-／A+，或 Ctrl + 滑鼠滾輪）
- 雙擊裝置、按「開啟網頁」或右鍵，用瀏覽器開啟裝置管理頁
- 可只顯示 AV 裝置、可匯出 JSON

## Windows 11 安裝

1. 安裝 [Python 3.10+](https://www.python.org/downloads/)，安裝時勾選 **Add python.exe to PATH**。
2. 雙擊 `run.bat`。它會自動建立 `.venv`、安裝套件並啟動視窗。

若 Windows 跳出 Microsoft Store 而不是 Python，到 **設定 → 應用程式 → 進階應用程式設定 → 應用程式執行別名**，把 `python.exe` / `python3.exe` 關掉，或改用官網安裝包。

手動執行也可以：

```bat
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

`tkinter` 是 Windows 官方 Python 內建套件，不需另外安裝。

## 使用方式

1. 在下拉選單選擇要觀察的網路卡（例如連 Dante／NDI 交換器的那張）。
2. 可調整探索秒數；子網不大時建議開啟「Ping／ARP 掃描子網」。
3. 按 **搜尋裝置**。
4. 左側點選裝置，右側查看「一般」與「AV over IP」分頁。
5. 頂部 **A-／A+** 可調字體；雙擊裝置或按 **開啟網頁** 會用瀏覽器開啟該裝置網頁。

子網大於 `/24` 時，ARP 掃描只會掃前 254 個位址，並搭配 mDNS／SSDP／SAP 被動探索。

## 可辨識的 AV over IP 線索

| 來源 | 協定／裝置 |
|------|------------|
| mDNS | Dante（ARC／CMC／DBC／Channel）、NDI、Ravenna、AES67、NMOS、RTSP、ONVIF、Q-SYS、Shure、AirPlay、Blackmagic |
| SAP／SDP | AES67 音訊串流（編碼、取樣率、聲道、ptime、PTP） |
| HTTP | NMOS IS-04 Node（ST 2110 常見） |
| 埠探測 | RTSP 554、NDI 5960、NMOS 3211、VISCA 52381、SRT 9000 等 |
| MAC OUI | Audinate（Dante）、Blackmagic、Yamaha、AJA、Crestron、Extron、Shure、QSC 等 |

埠探測只連常見影音／管理埠，不是全埠掃描。

## 權限說明

一般使用者即可執行。系統管理員權限或允許 ICMP 通過防火牆時，ARP／Ping 結果會較完整。mDNS／SSDP／SAP 需要該網卡能收發區網群播；公司網路若關閉群播，這類裝置可能只會出現在 ARP 清單。

## 測試

```bat
python -m pip install -r requirements-dev.txt
python -m pytest
```

## 專案結構

```
main.py                 進入點
app/gui.py              視窗介面
app/nic.py              網路卡列舉
app/discovery.py        探索流程
app/avoip.py            AV over IP 分類與 SDP 解析
app/scanners/           ARP、mDNS、SSDP、SAP、NMOS、ONVIF
tests/                  單元測試
```
