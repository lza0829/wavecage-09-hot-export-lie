# 第二次绿态运行存档（20261211-082329）：主机内存/换页卡顿

运行中路径一、路径二主体全部通过（含 P2 烫手 ASAN 108ms 净），随后主机
内存压力（MemTotal 3.3G、Swap 1G 几乎用满、load 15–22）引发集群式子进程停顿：
- safe sine_safe 的 /api/asan 触发服务端 60s 看门狗；SIGKILL 后子进程陷入
  D 态（换页/9p I/O），收尾共 107.8s，返回合成“求解超时（看门狗）”，安检 fail-closed 记红；
- cross-04 旁侧 drill_asan_clean 同样卡顿（process_faults 累计 2）；
- 脚本末尾 oob_drill 直跑 60s 超时（旧版脚本未捕获，报告未生成）。

同一时段前后的对照证明应用与二进制无误：
- 08:16 直跑 ASAN cfl_hot 三次 545/269/320ms 且干净；
- 08:31 经 API 连续 6 次 sine_safe 求解 29–180ms 全绿；
- 第一次运行存档中 oob_drill ASAN 对照 rc=-6 命中 AddressSanitizer。

处置：脚本 oob 对照已加超时捕获+重试；看门狗余量已放宽；停掉无关 Vite 释放内存，
重启干净后端后重跑，权威报告以 green 根目录最新戳为准。本目录保留全部原始 JSON。
