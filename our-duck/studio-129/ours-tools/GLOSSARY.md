# Translation rules for Our Duck Studio (zh -> en)

<!-- written 2026-12-08 per Dhruv ("our version", English). Replace whole when it changes. -->

Who reads it: Dhruv, the duck's owner. He builds and drives the duck himself. He wants **super short, simple English**.
The text is UI text of a robot control console: buttons, status lines, warnings, step-by-step instructions,
error reasons, log lines. Safety text (servos, go limp, calibration, IMU) must be exact: never soften or drop a
condition, a number, a unit, a "don't", or an order of steps.

## Output rules
1. Plain English only. No Chinese characters left. No emojis.
2. Keep every placeholder `{0}`, `{1}`, ... exactly (same ones, same count); you may move them to fit English order.
3. Keep numbers, units (°C, V, A, %, ms, s, Hz, mm, deg/°), IDs, file paths, command names, code words
   (robotd, padd, mediad, configd, tofd, netcheck, verify-imu, busStatus, ToF, IMU, BNO085, Wi-Fi, SSH, HOME,
   ONNX, R3, L1 ...) exactly as written.
4. Keep symbols that are not Chinese (✓ ✗ › → · — …) as they are. Turn Chinese punctuation into English
   punctuation: `，`->`, ` `。`->`. ` `：`->`: ` `（）`->`()` `「」`/`“”`->`"..."` `、`->`, `.
5. Short. A button stays 1-3 words. A status stays a phrase. Drop filler, keep every fact.
6. Sentence case ("Go limp", not "Go Limp"). No trailing period on buttons and short labels.
7. A fragment stays a fragment: translate exactly the piece given; it will be glued to other pieces.
   Keep leading/trailing spaces and punctuation of the fragment.
8. When unsure what a short fragment means, open the source file listed for it and read around it.

## Glossary (always use these)
| Chinese | English |
|---|---|
| 鸭子 | duck |
| 主程序 | robotd |
| 卸力 / 一键卸力 | go limp (button: "Go limp") |
| 已卸力 | limp |
| 急停 | emergency stop |
| 使能 / 失能 | enable / disable (torque or policy) |
| 舵机 | servo |
| 总线 / 舵机总线 | servo bus |
| 接管（总线） | take over (the bus) |
| 交还主程序 | hand back to robotd |
| 零位 | zero position |
| 标定 | calibrate / calibration |
| 标定模式 | calibration mode |
| 运动模式 | motion mode |
| 限位 | joint limit |
| 安装方向 | mount orientation |
| 前倾 / 后倾 / 左倾 / 右倾 | tilt forward / back / left / right |
| 低头 / 抬头 | nose down / nose up |
| 粗校 | quick calibration |
| 站姿 | standing pose |
| 坐姿 | sitting pose |
| 站起 / 站立 | stand up / standing |
| 坐下 | sit down |
| 起身 | get up |
| 摔倒 | fall |
| 托住 / 扶稳 | hold it / hold it steady |
| 提起来 | lift it |
| 上手清单 | setup checklist |
| 写进主程序 | write to robotd |
| 回读 | read back |
| 手柄 | controller |
| 虚拟手柄 | on-screen controller |
| 配对 | pair |
| 改键 / 映射 | remap / mapping |
| 摇杆 | stick |
| 回中 | re-center |
| 模型 | model |
| 策略 | policy |
| 走路模型 | walk model |
| 热点 | hotspot |
| 配网 | Wi-Fi setup |
| 诊断包 | diagnostics bundle |
| 日志 | logs |
| 总览 | overview |
| 设置 / 更多 | settings / more |
| 摄像头 | camera |
| 测试画面 / 测试图案 | test pattern |
| 电量 | battery level |
| 主板 | board |
| 配套驱动 | companion drivers |
| 软件更新 | software update |
| 回退 | roll back |
| 追激光 | chase laser |
| 灵动 | lively mode |
| 动作 | motion |
| 录制 / 回放 | record / play back |
| 语音 | voice |
| 小助手（root 小助手） | helper (root helper) |
| 网页 | web page |
