# Versión simplificada de la librería BME280 para MicroPython
# Basada en el trabajo de robert-hh en el foro de MicroPython

from micropython import const
import time

# Direcciones I2C
BME280_I2C_ADDR = const(0x76) # Dirección por defecto, puede ser 0x77

class BME280:
    def __init__(self, i2c=None):
        if i2c is None:
            raise ValueError("Se requiere un objeto I2C")
        self.i2c = i2c
        self.addr = BME280_I2C_ADDR
        self._load_calibration()
        # Configuración para forzar una medición
        self.i2c.writeto_mem(self.addr, 0xF2, b'\x01') # ctrl_hum, 1x oversampling
        self.i2c.writeto_mem(self.addr, 0xF4, b'\x27') # ctrl_meas, temp/press 1x oversampling, normal mode

    def _read_register(self, reg, nbytes=1):
        return self.i2c.readfrom_mem(self.addr, reg, nbytes)

    def _load_calibration(self):
        # Cargar coeficientes de calibración
        self.dig_T1 = self._read_ushort(0x88)
        self.dig_T2 = self._read_short(0x8A)
        self.dig_T3 = self._read_short(0x8C)
        self.dig_P1 = self._read_ushort(0x8E)
        self.dig_P2 = self._read_short(0x90)
        self.dig_P3 = self._read_short(0x92)
        self.dig_P4 = self._read_short(0x94)
        self.dig_P5 = self._read_short(0x96)
        self.dig_P6 = self._read_short(0x98)
        self.dig_P7 = self._read_short(0x9A)
        self.dig_P8 = self._read_short(0x9C)
        self.dig_P9 = self._read_short(0x9E)
        self.dig_H1 = self._read_byte(0xA1)
        self.dig_H2 = self._read_short(0xE1)
        self.dig_H3 = self._read_byte(0xE3)
        h4 = self._read_byte(0xE4)
        h5 = self._read_byte(0xE5)
        self.dig_H4 = (h4 << 4) | (h5 & 0x0F)
        self.dig_H5 = (self._read_byte(0xE6) << 4) | (h5 >> 4)
        self.dig_H6 = self._read_char(0xE7)

    def _read_byte(self, reg):
        return self.i2c.readfrom_mem(self.addr, reg, 1)[0]
    
    def _read_char(self, reg):
        b = self._read_byte(reg)
        if b > 127: b -= 256
        return b

    def _read_short(self, reg):
        b = self.i2c.readfrom_mem(self.addr, reg, 2)
        val = (b[1] << 8) | b[0]
        if val > 32767: val -= 65536
        return val

    def _read_ushort(self, reg):
        b = self.i2c.readfrom_mem(self.addr, reg, 2)
        return (b[1] << 8) | b[0]
    
    def read_raw_data(self):
        # Leer todos los registros de datos en una sola vez
        data = self._read_register(0xF7, 8)
        raw_press = (data[0] << 12) | (data[1] << 4) | (data[2] >> 4)
        raw_temp = (data[3] << 12) | (data[4] << 4) | (data[5] >> 4)
        raw_hum = (data[6] << 8) | data[7]
        return (raw_temp, raw_press, raw_hum)

    def read_compensated_data(self):
        raw_temp, raw_press, raw_hum = self.read_raw_data()
        
        # Compensación de Temperatura
        var1 = (((raw_temp >> 3) - (self.dig_T1 << 1)) * self.dig_T2) >> 11
        var2 = (((((raw_temp >> 4) - self.dig_T1) * ((raw_temp >> 4) - self.dig_T1)) >> 12) * self.dig_T3) >> 14
        t_fine = var1 + var2
        temp = (t_fine * 5 + 128) >> 8
        
        # Compensación de Presión
        var1 = t_fine - 128000
        var2 = var1 * var1 * self.dig_P6
        var2 = var2 + ((var1 * self.dig_P5) << 17)
        var2 = var2 + (self.dig_P4 << 35)
        var1 = ((var1 * var1 * self.dig_P3) >> 8) + ((var1 * self.dig_P2) << 12)
        var1 = (((1 << 47) + var1)) * self.dig_P1 >> 33
        if var1 == 0:
            pressure = 0
        else:
            p = 1048576 - raw_press
            p = (((p << 31) - var2) * 3125) // var1
            var1 = (self.dig_P9 * (p >> 13) * (p >> 13)) >> 25
            var2 = (self.dig_P8 * p) >> 19
            p = ((p + var1 + var2) >> 8) + (self.dig_P7 << 4)
            pressure = p / 256.0
        
        # Compensación de Humedad
        h = t_fine - 76800
        h = (((((raw_hum << 14) - (self.dig_H4 << 20) - (self.dig_H5 * h)) + 16384) >> 15) * (((((((h * self.dig_H6) >> 10) * (((h * self.dig_H3) >> 11) + 32768)) >> 10) + 2097152) * self.dig_H2 + 8192) >> 14))
        h = h - (((((h >> 15) * (h >> 15)) >> 7) * self.dig_H1) >> 4)
        h = 0 if h < 0 else h
        h = 419430400 if h > 419430400 else h
        humidity = h >> 12

        return (temp / 100.0, pressure / 100.0, humidity / 1024.0)

    @property
    def values(self):
        t, p, h = self.read_compensated_data()
        return ("{:.1f}C".format(t), "{:.1f}%".format(h), "{:.1f}hPa".format(p))