import sys, bisect; from sp1sim import *; from collections import Counter
def syms(elf=FW.replace('.bin', '.elf')):
    o = subprocess.run([NM_TOOL, elf], capture_output=True, text=True).stdout
    return sorted((int(q[0], 16) & ~1, q[2]) for q in (l.split() for l in o.splitlines()) if len(q) == 3 and q[1] in 'Tt' and not q[2].startswith('$'))
if __name__ == '__main__':
    d = SP1(mips=48); u = Link(d); f = syms(); a = [x[0] for x in f]
    try:
        on(d); d.cmd('panel Plug'); d.run(.4); u.open(); d.run(.2); d.tap('PLAY'); u.send(b'l' + song([R(2, 7, 11)] * 4)); d.run(1); print(last(u.take())['load'])
        n = Counter()
        for i in range(4000):
            d.cmd(f'emulation RunFor "0.000{137 + i % 23:03d}"'); pc = int(d.cmd('cpu PC').split()[0], 16); k = bisect.bisect_right(a, pc) - 1; n[f[k][1]] += 1
        for k, v in n.most_common(32): print(f'{v / 40:5.1f} %  {k}')
        c = d.cmd('cpu ExecutedInstructions'); d.run(.5); print(c, d.cmd('cpu ExecutedInstructions'), last(u.take()))
    finally: d.close()
