"""Pure state machine for a cooling/warmup GLD experiment.

Power transitions require an independently confirmed device readback. No
elapsed time is credited before OFF is confirmed; a reboot or lost link makes
the run incomplete instead of silently continuing with an unknown state.
"""
from __future__ import annotations


class Study:
    def __init__(self, cooling_seconds=600, stable_seconds=3600, power_timeout_seconds=10):
        if cooling_seconds <= 0 or stable_seconds <= 0 or power_timeout_seconds <= 0:
            raise ValueError('durations must be positive')
        self.cooling_seconds = cooling_seconds
        self.stable_seconds = stable_seconds
        self.power_timeout_seconds = power_timeout_seconds
        self.wait_started = None
        self.phase = 'menunggu_mati'
        self.cool_started = None
        self.warm_started = None
        self.stable_started = None
        self.reason = ''
        self.last_time = None

    def tick(self, now, *, power, fresh, statuses=None):
        if self.phase in ('selesai', 'error'):
            return None
        if self.last_time is not None and now < self.last_time:
            return self.fail('waktu monoton mundur')
        self.last_time = now
        if type(power) is not bool:
            if self.phase in ('menunggu_mati', 'menunggu_nyala'):
                if self.wait_started is None:
                    self.wait_started = now
                if now - self.wait_started < self.power_timeout_seconds:
                    return None
                return self.fail('pembacaan PCF tidak terkonfirmasi dalam batas waktu')
            return self.fail('status power sensor tidak diketahui')
        if self.phase == 'menunggu_mati':
            if self.wait_started is None:
                self.wait_started = now
            if power is False:
                self.cool_started = now
                self.phase = 'pendinginan'
                self.wait_started = None
            elif now - self.wait_started >= self.power_timeout_seconds:
                return self.fail('power sensor tidak terkonfirmasi mati')
            return None
        if self.phase == 'pendinginan':
            if power is not False:
                return self.fail('sensor menyala saat pendinginan')
            if now - self.cool_started >= self.cooling_seconds:
                self.phase = 'menunggu_nyala'
                self.wait_started = now
                return 'nyalakan_sensor'
            return None
        if self.phase == 'menunggu_nyala':
            if power is True:
                self.warm_started = now
                self.phase = 'pemanasan'
                self.wait_started = None
            elif now - self.wait_started >= self.power_timeout_seconds:
                return self.fail('power sensor tidak terkonfirmasi menyala')
            return None
        if power is not True:
            return self.fail('sensor mati saat pemanasan atau perekaman')
        if self.phase == 'pemanasan' and fresh and isinstance(statuses, dict) and len(statuses) == 8 and all(x == 'Stabil' for x in statuses.values()):
            self.stable_started = now
            self.phase = 'satu_jam'
            return 'semua_stabil'
        if self.phase == 'satu_jam' and now - self.stable_started >= self.stable_seconds:
            self.phase = 'selesai'
            return 'selesai'
        return None

    def fail(self, reason):
        self.reason = reason
        self.phase = 'error'
        return 'error'
