# Adaptado de https://github.com/robert-hh/micropython-ina219
# Es una versión ligera y sin dependencias externas como 'logging'.

from micropython import const
from time import sleep

# Registros
_REG_CONFIG = const(0x00)
_REG_SHUNTVOLTAGE = const(0x01)
_REG_BUSVOLTAGE = const(0x02)
_REG_POWER = const(0x03)
_REG_CURRENT = const(0x04)
_REG_CALIBRATION = const(0x05)

# Configuración
_RST = const(0x8000)
_BRNG_16V = const(0x0000)
_BRNG_32V = const(0x2000)
_GAIN_1_40MV = const(0x0000)
_GAIN_2_80MV = const(0x0800)
_GAIN_4_160MV = const(0x1000)
_GAIN_8_320MV = const(0x1800)
_ADC_9BIT_1S = const(0x0000)
_ADC_10BIT_1S = const(0x0008)
_ADC_11BIT_1S = const(0x0010)
_ADC_12BIT_1S = const(0x0018)
_ADC_2S_1060US = const(0x0048)
_ADC_4S_2130US = const(0x0050)
_ADC_8S_4260US = const(0x0058)
_ADC_16S_8510US = const(0x0060)
_ADC_32S_17MS = const(0x0068)
_ADC_64S_34MS = const(0x0070)
_ADC_128S_68MS = const(0x0078)
_MODE_POWER_DOWN = const(0x00)
_MODE_SHUNT_TRIG = const(0x01)
_MODE_BUS_TRIG = const(0x02)
_MODE_SHUNT_BUS_TRIG = const(0x03)
_MODE_ADC_OFF = const(0x04)
_MODE_SHUNT_CONT = const(0x05)
_MODE_BUS_CONT = const(0x06)
_MODE_SHUNT_BUS_CONT = const(0x07)

class INA219:
    def __init__(self, shunt_ohms, i2c, address=0x40, max_amps=None):
        self._i2c = i2c
        self._address = address
        self._shunt_ohms = shunt_ohms
        self._max_amps = max_amps
        self._current_lsb = 0
        self._power_lsb = 0
        self._calibration = 0

    def _write_register(self, reg, value):
        self._i2c.writeto_mem(self._address, reg, bytearray([(value >> 8) & 0xFF, value & 0xFF]))

    def _read_register(self, reg):
        buf = self._i2c.readfrom_mem(self._address, reg, 2)
        return (buf[0] << 8) | buf[1]

    def configure(self, voltage_range=_BRNG_32V, gain=_GAIN_8_320MV, bus_adc=_ADC_12BIT_1S, shunt_adc=_ADC_12BIT_1S):
        config = voltage_range | gain | bus_adc | shunt_adc | _MODE_SHUNT_BUS_CONT
        self._write_register(_REG_CONFIG, config)
        self.calibrate()

    def calibrate(self, bus_volts_max=32, shunt_volts_max=0.32, max_amps=None):
        if max_amps is None:
            max_amps = self._max_amps
        
        if max_amps is None:
            raise ValueError("max_amps must be provided to calibrate")

        self._current_lsb = max_amps / 32767
        self._calibration = int(0.04096 / (self._current_lsb * self._shunt_ohms))
        self._power_lsb = self._current_lsb * 20
        self._write_register(_REG_CALIBRATION, self._calibration)

    def voltage(self):
        """Devuelve el voltaje del bus en Volts."""
        value = self._read_register(_REG_BUSVOLTAGE)
        return float(value >> 3) * 0.004

    def shunt_voltage(self):
        """Devuelve el voltaje del shunt en milivoltios."""
        value = self._read_register(_REG_SHUNTVOLTAGE)
        if value > 32767: value -= 65536
        return value * 0.01

    def current(self):
        """Devuelve la corriente en miliamperios (mA)."""
        if self._calibration == 0:
            self.calibrate(max_amps=3.2) # Calibración por defecto si no se ha hecho
        
        value = self._read_register(_REG_CURRENT)
        if value > 32767: value -= 65536
        return value * self._current_lsb * 1000

    def power(self):
        """Devuelve la potencia en milivatios (mW)."""
        if self._calibration == 0:
            self.calibrate(max_amps=3.2)
        
        value = self._read_register(_REG_POWER)
        return value * self._power_lsb * 1000