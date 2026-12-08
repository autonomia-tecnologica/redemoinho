"""QEMU argv and the QMP transport.

`qemu_args` mounts the machine line (KVM, ISO and/or disk, one user NIC, SPICE on a socket, optional
9p folders and QMP) and `qmp_send` is one QMP session over the unix socket, with a closed command
list. Both refuse a path, command or argument outside the closed form.
"""
import json
import os
import socket
import time

from redemoinho_vm_common import LibError
from redemoinho_vm_model import (
    DEFAULT_CPUS,
    DEFAULT_MEM_MB,
    QEMU_BIN,
    check_cpus,
    check_mem,
    check_path,
    check_shared,
    check_sock,
    mount_specs,
)

# Lista fechada de comandos QMP: nome -> argumentos aceitos (só estes). A ordem não importa;
# comando ou argumento fora daqui vira LibError, então nunca vira comando arbitrário no QEMU.
# input-send-event e send-key não entram por `qmp_request`: a mensagem vem de pointer_message,
# key_message ou type_messages, com eventos/qcodes montados a partir das listas fechadas.
QMP_COMMANDS = {
    "system_powerdown": (),
    "quit": (),
    "screendump": ("filename",),
    "input-send-event": ("events",),
    "send-key": ("keys", "hold-time"),
}
STRUCTURED_QMP = frozenset(("input-send-event", "send-key"))

def check_screenshot_path(path):
    """Arquivo do screendump: absoluto, sem '..' e com extensão .ppm (o QEMU grava PPM)."""
    check_path(path, "o arquivo do screenshot")
    if "/../" in f"/{path}/" or path.endswith("/.."):
        raise LibError("'..' no caminho do screenshot: recuso")
    if not path.endswith(".ppm"):
        raise LibError(f"o screendump grava .ppm; converta depois (recebi {path!r})")

def qemu_args(iso, sock, disk=None, mem=DEFAULT_MEM_MB, cpus=DEFAULT_CPUS, qmp=None,
              headless=False, shared=None, mounts=None, stat=True, ephemeral=False):
    """argv do QEMU: KVM, ISO só leitura como CD e/ou disco virtio, uma placa user (slirp) e SPICE em socket.

    Boot: com ISO e disco, CD primeiro (instalação); só ISO, CD; só disco, disco.
    qmp: socket unix do QMP (desligamento e screendump pelo `redemoinho vm`); sem ele, sem -qmp.
    headless: `-display none`, sem janela local; o servidor SPICE continua no socket (screendump
    e `redemoinho vm view` seguem funcionando). Com janela, a GPU é `virtio-vga-gl` e o SPICE liga
    `gl=on`; headless usa `virtio-vga` sem GL, porque o screendump do QMP exige o caminho de
    software.
    shared: pasta 9p da VM (`<vmdir>/shared`, tag hostshare); sem ela, o guest não vê o host.
    mounts: pastas extras do host (`HOST[:TAG[:ro]]`), cada uma com a própria tag 9p e
    `security_model=none` (funciona em sshfs, onde `mapped-xattr` não existe); sem elas,
    só a shared. `stat=False` pula o `isdir` local (o helper roda como root; o `setpriv`
    dele confere o diretório como o usuário que chamou). O canal do `qemu-guest-agent`
    (QGA) usa `<pasta do socket SPICE>/qga.sock`, derivado daqui.
    ephemeral: `-snapshot` do QEMU; o disco é aberto como rascunho e as mudanças somem no fim.
    """
    if not iso and not disk:
        raise LibError("precisa de ISO, de disco ou dos dois")
    if iso:
        check_path(iso, "o ISO")
    if disk:
        check_path(disk, "o disco")
    if shared is not None:
        check_shared(shared)
    extra_mounts = mount_specs(mounts, stat)
    check_sock(sock, "o socket SPICE")
    qga = os.path.join(os.path.dirname(sock), "qga.sock")
    check_sock(qga, "o socket do qemu-guest-agent")
    if qmp is not None:
        check_sock(qmp, "o socket QMP")
    check_mem(mem)
    check_cpus(cpus)
    order = ("d" if iso else "") + ("c" if disk else "")
    vga = "virtio-vga" if headless else "virtio-vga-gl"
    spice = f"unix=on,addr={sock},disable-ticketing=on"
    if not headless:
        spice += ",gl=on"
    argv = [
        QEMU_BIN,
        "-name", "redemoinho-vm",
        "-enable-kvm", "-cpu", "host",
        "-machine", "q35",
        "-smp", str(cpus),
        "-m", str(mem),
    ]
    if ephemeral:
        argv += ["-snapshot"]
    if iso:
        argv += ["-drive", f"file={iso},media=cdrom,readonly=on,format=raw"]
    if disk:
        argv += ["-drive", f"file={disk},if=virtio,format=qcow2"]
    if shared is not None:
        argv += ["-virtfs",
                 f"local,path={shared},mount_tag=hostshare,security_model=mapped-xattr"]
    for host, tag, ro in extra_mounts:
        opts = f"local,path={host},mount_tag={tag},security_model=none"
        if ro:
            opts += ",readonly=on"
        argv += ["-virtfs", opts]
    argv += [
        "-boot", f"order={order}",
        "-netdev", "user,id=vpnnet",
        "-device", "virtio-net-pci,netdev=vpnnet",
        "-device", vga,
    ]
    if headless:
        argv += ["-display", "none"]
    argv += [
        "-device", "virtio-serial-pci",
        "-chardev", "spicevmc,id=vdagent,name=vdagent",
        "-device", "virtserialport,chardev=vdagent,name=com.redhat.spice.0",
        "-chardev", f"socket,id=qga,path={qga},server=on,wait=off",
        "-device", "virtserialport,chardev=qga,name=org.qemu.guest_agent.0",
        "-spice", spice,
        "-device", "qemu-xhci,id=xhci",
        "-device", "usb-tablet,bus=xhci.0",
        "-no-reboot",
    ]
    if qmp is not None:
        argv += ["-qmp", f"unix:{qmp},server=on,wait=off"]
    return argv


def qmp_message(execute, filename=None):
    """Mensagem (dict) de um comando simples da lista fechada: desligar, quit ou screendump.

    `filename` só vale para screendump; em qualquer outro comando ele é recusado, e screendump
    sem ele também. input-send-event/send-key não passam por aqui (têm montagem própria).
    """
    accepted = QMP_COMMANDS.get(execute)
    if accepted is None:
        raise LibError(f"comando QMP fora da lista: {execute!r}")
    if execute in STRUCTURED_QMP:
        raise LibError(f"{execute} não aceita linha solta: use pointer/key/type")
    if "filename" in accepted:
        check_screenshot_path(filename)
        message = {"execute": execute, "arguments": {"filename": filename}}
    elif filename is not None:
        raise LibError(f"{execute} não aceita argumentos")
    else:
        message = {"execute": execute}
    return message


def qmp_request(execute, filename=None):
    """Linha JSON do QMP para um comando simples da lista fechada."""
    return json.dumps(qmp_message(execute, filename)) + "\n"


def qmp_send(sock_path, messages, timeout=10, pauses=None):
    """Uma sessão QMP: manda as mensagens (dicts) em ordem e devolve as respostas.

    `pauses` mapeia o índice da mensagem para os segundos de espera antes dela; o
    `click` usa isso para segurar o botão entre down e up. Usado por `pointer`,
    `type` (uma mensagem `send-key` por caractere na mesma conexão).
    Erro de conexão ou de comando vira LibError: a VM pode já ter saído.
    """
    check_sock(sock_path, "o socket QMP")
    if not messages:
        raise LibError("nada para mandar ao QMP")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(sock_path)
            f = s.makefile("rwb")
            if not f.readline().startswith(b'{"QMP"'):
                raise LibError("socket QMP não respondeu como QMP")
            f.write(b'{"execute": "qmp_capabilities"}\n')
            f.flush()
            _qmp_reply(f)
            replies = []
            for index, message in enumerate(messages):
                delay = pauses.get(index) if pauses else None
                if delay:
                    time.sleep(delay)
                f.write((json.dumps(message) + "\n").encode())
                f.flush()
                reply = _qmp_reply(f)
                if "error" in reply:
                    raise LibError(
                        f"QMP recusou {message['execute']}: "
                        f"{reply['error'].get('desc', reply['error'])}"
                    )
                replies.append(reply)
    except OSError as e:
        raise LibError(f"sem resposta do socket QMP ({e})")
    return replies


def qmp_run(sock_path, execute, filename=None, timeout=10):
    """Handshake do QMP no socket, manda um comando simples e devolve a resposta."""
    return qmp_send(sock_path, [qmp_message(execute, filename)], timeout)[0]


def _qmp_reply(f):
    """Lê linhas até uma resposta ("return" ou "error"); eventos assíncronos são ignorados."""
    while True:
        raw = f.readline()
        if not raw:
            raise LibError("socket QMP fechou antes da resposta")
        msg = json.loads(raw)
        if "return" in msg or "error" in msg:
            return msg

