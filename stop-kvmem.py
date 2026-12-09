"""Stop any leftover KVMem / PolyStrata server and wait until port 18200 is free.

Called by the START-KVMem-*.bat launchers before starting, so double-clicking
twice in a row never fails with "port 18200 is already in use".
"""
import socket
import sys
import time

PORT = 18200


def stop_leftovers():
    try:
        import psutil
    except ImportError:
        return
    victims = []
    for p in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            name = p.info['name'] or ''
            cmd = ' '.join(p.info['cmdline'] or [])
            if name.lower() == 'strata-poly.exe':
                victims.append(p)
            elif name.lower().startswith('python') and 'polystrata' in cmd and 'server.py' in cmd:
                victims.append(p)
            elif name.lower().startswith('python') and 'uiserver.py' in cmd:
                victims.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    for p in victims:
        try:
            p.kill()
            print('[cleanup] stopped pid %d (%s)' % (p.pid, p.info.get('name')))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    if victims:
        try:
            psutil.wait_procs(victims, timeout=8)
        except Exception:
            pass


def port_free(port):
    s = socket.socket()
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind(('127.0.0.1', port))
        return True
    except OSError:
        return False
    finally:
        s.close()


listen_state = ''

# A TIME_WAIT socket does not block a fresh bind; only LISTENING does.
if port_free(PORT):
    sys.exit(0)

stop_leftovers()
for _ in range(20):
    if port_free(PORT):
        print('[cleanup] port %d is free' % PORT)
        sys.exit(0)
    time.sleep(0.5)

print('[cleanup] WARNING: port %d is still in use by another program.' % PORT)
print('[cleanup] Close that program, or edit the --port value in the .bat file.')
sys.exit(0)
