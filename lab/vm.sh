#!/bin/bash
# vm.sh start|stop|reset
set -e
cd "${SONIC_LAB_DIR:-$HOME/sonic-lab}"
case "$1" in
  reset)
    rm -f run.qcow2
    qemu-img create -q -f qcow2 -b base.qcow2 -F qcow2 run.qcow2 ;;
  start)
    qemu-system-x86_64 -enable-kvm -cpu host -m 4096 -smp 2 \
      -drive file=run.qcow2,if=virtio \
      -netdev user,id=mgmt,hostfwd=tcp::2222-:22 -device e1000,netdev=mgmt \
      -display none \
      -chardev socket,id=ser0,path=serial.sock,server=on,wait=off,logfile=serial.log \
      -serial chardev:ser0 \
      -monitor unix:mon.sock,server,nowait \
      -daemonize -pidfile vm.pid ;;
  stop)
    pid=$(cat vm.pid 2>/dev/null || true)
    # act only on a QEMU process: a stale vm.pid may name something else
    if [ -n "$pid" ] && grep -q '^qemu-system' "/proc/$pid/comm" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 100); do            # wait up to 20 s for it to exit
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.2
      done
      kill -9 "$pid" 2>/dev/null || true
      while kill -0 "$pid" 2>/dev/null; do sleep 0.2; done
    fi
    rm -f vm.pid ;;
  console)
    exec socat -,raw,echo=0,escape=0x1d UNIX-CONNECT:serial.sock ;;
esac
