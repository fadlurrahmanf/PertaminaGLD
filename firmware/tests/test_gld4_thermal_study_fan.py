"""Run the compiled fan scheduler without a physical board."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CXX = os.environ.get('CXX', str(Path.home() / '.platformio/packages/toolchain-gccmingw32/bin/g++.exe'))
PROGRAM = r'''
#include <cassert>
#include "Gld4ThermalStudyFan.h"
int main() {
 pgl::gld::Gld4ThermalStudyFan fan;
 fan.start(0);
 assert(!fan.tick(0));
 assert(!fan.tick(119999));
 assert(fan.tick(120000));
 for (unsigned t=120005; t<=124505; t+=500) assert(fan.tick(t));
 assert(!fan.tick(124506));
 assert(!fan.tick(124507)); assert(!fan.tick(124508));
 assert(!fan.tick(179999));
 assert(!fan.tick(180000));
 assert(fan.tick(180001));
 fan.start(300000); assert(!fan.tick(300000));
 assert(!fan.tick(419999)); assert(fan.tick(420000));
}
'''


class ThermalFanTest(unittest.TestCase):
    def test_actual_scheduler_timing_and_reset(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'fan.cpp'
            exe = Path(directory) / 'fan.exe'
            source.write_text(PROGRAM, encoding='utf-8')
            env = dict(os.environ)
            env['PATH'] = str(Path(CXX).parent) + os.pathsep + env.get('PATH', '')
            subprocess.run([CXX, '-std=c++14', '-static', '-I', str(ROOT / 'firmware/gld/include'), str(source), '-o', str(exe)], check=True, env=env)
            subprocess.run([str(exe)], check=True, capture_output=True, env=env)


if __name__ == '__main__':
    unittest.main()
