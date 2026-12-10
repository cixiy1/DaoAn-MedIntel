#!/usr/bin/env bash
# 稻安智医 - 守护树莓派连到指定无线网络，断线后无限循环重连。
# 由 systemd 拉起（yukiho-wifi.service），不手工执行。
set -u

IFACE=wlan0
TARGET_SSID=Yukiho
# NetworkManager 里可能存了多份指向同一 SSID 的配置，按顺序尝试
PROFILES=(Yukiho "Yukiho 1")
IDLE_INTERVAL=20
RETRY_INTERVAL=10

log() { printf '%s [wifi] %s\n' "$(date '+%F %T')" "$*"; }

# 当前 wlan0 实际关联的 SSID；未连接时输出空
current_ssid() {
    nmcli -t -f ACTIVE,SSID device wifi list --rescan no 2>/dev/null \
        | awk -F: '$1=="yes"{sub(/^yes:/,"");print;exit}'
}

radio_on() {
    nmcli radio wifi 2>/dev/null | grep -q enabled && return 0
    log "无线射频被关闭，重新打开"
    nmcli radio wifi on >/dev/null 2>&1
    sleep 3
}

# 尝试按保存的配置连上目标 SSID；任一配置成功即返回 0
try_connect() {
    local profile
    for profile in "${PROFILES[@]}"; do
        log "尝试用配置「${profile}」连接"
        nmcli --wait 25 connection up id "${profile}" >/dev/null 2>&1
        sleep 2
        if [ "$(current_ssid)" = "${TARGET_SSID}" ]; then
            log "已连上 ${TARGET_SSID}（配置「${profile}」）"
            return 0
        fi
    done
    return 1
}

log "守护启动：目标 SSID=${TARGET_SSID}，网卡=${IFACE}"
while true; do
    radio_on
    if [ "$(current_ssid)" = "${TARGET_SSID}" ]; then
        sleep "${IDLE_INTERVAL}"
        continue
    fi

    log "当前未关联 ${TARGET_SSID}，开始重连"
    if try_connect; then
        sleep "${IDLE_INTERVAL}"
        continue
    fi

    log "本轮重连失败，${RETRY_INTERVAL}s 后重试"
    sleep "${RETRY_INTERVAL}"
done
