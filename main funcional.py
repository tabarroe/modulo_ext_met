# main.py - MÓDULO EXTERIOR v4 (Enfoque en Robustez)

from machine import Pin, I2C, reset
from time import sleep_ms, time
import network
import gc
from umqtt.simple import MQTTClient
import bme280  
import ssd1306

# --- CONFIGURACIÓN ---
# (La configuración de pines, WiFi y MQTT se queda igual)
I2C_BUS_BME=0; PIN_SCL_BME=22; PIN_SDA_BME=21
I2C_BUS_OLED=1; PIN_SCL_OLED=19; PIN_SDA_OLED=18
PIN_TOUCH = 4
OLED_WIDTH = 128; OLED_HEIGHT = 64
WIFI_SSID = 'MIWIFI_NPet'; WIFI_PASSWORD = 'tpapCrdb'
MQTT_BROKER_IP = '192.168.1.184'; CLIENT_ID = 'esp32_exterior_robust'
TOPIC_TEMP='estacion/exterior/temperatura'; TOPIC_HUM='estacion/exterior/humedad'
TOPIC_PRES='estacion/exterior/presion'; TOPIC_STATUS='estacion/exterior/estado'
PUBLISH_INTERVAL_MIN = 1
ACTIVE_PUBLISH_INTERVAL_SEC = 30
SCREEN_TIMEOUT_SEC = 30
# Nuevo: si falla la publicación 5 veces seguidas, se reinicia
MAX_PUBLISH_FAILS = 5

# --- INICIALIZACIÓN ---
i2c_bme = I2C(I2C_BUS_BME, scl=Pin(PIN_SCL_BME), sda=Pin(PIN_SDA_BME))
i2c_oled = I2C(I2C_BUS_OLED, scl=Pin(PIN_SCL_OLED), sda=Pin(PIN_SDA_OLED))
bme = bme280.BME280(i2c=i2c_bme)
oled = ssd1306.SSD1306_I2C(OLED_WIDTH, OLED_HEIGHT, i2c_oled)
touch_pin = Pin(PIN_TOUCH, Pin.IN)
wlan = network.WLAN(network.STA_IF)

# --- FUNCIONES ---
# (Las funciones conectar_wifi, publicar_datos y actualizar_pantalla son las mismas de la versión estable)
def conectar_wifi():
    if wlan.isconnected(): return True
    wlan.active(True); wlan.connect(WIFI_SSID, WIFI_PASSWORD)
    for _ in range(15):
        if wlan.isconnected(): print("Wi-Fi OK"); return True
        sleep_ms(1000)
    print("Fallo Wi-Fi"); return False

def publicar_datos(temp, hum, pres):
    # ... (sin cambios, la función ya es robusta)
    if not wlan.isconnected(): print("No hay Wi-Fi"); return False
    try:
        client = MQTTClient(CLIENT_ID, MQTT_BROKER_IP)
        client.lw_topic = TOPIC_STATUS; client.lw_msg = b'offline'; client.lw_retain = True
        if client.connect() == 0:
            client.publish(TOPIC_TEMP,f'{temp:.2f}'.encode(),retain=True); client.publish(TOPIC_HUM,f'{hum:.2f}'.encode(),retain=True)
            client.publish(TOPIC_PRES,f'{pres:.0f}'.encode(),retain=True); client.publish(TOPIC_STATUS,b'online',retain=True)
            client.disconnect(); print(f"Publicado: T={temp:.1f}"); return True
    except Exception as e: print(f"Error MQTT: {e}")
    return False

def actualizar_pantalla(temp, hum, pres):
    oled.poweron(); oled.fill(0); oled.text("--- EXTERIOR ---", 5, 0); oled.text(f"Temp: {temp:.1f}C", 0, 20)
    oled.text(f"Hum:  {hum:.1f}%", 0, 35); oled.text(f"Pres: {pres:.0f}hPa", 0, 50); oled.show()
    
# --- LÓGICA PRINCIPAL ---
last_publish_time = 0
last_touch_time = time()
modo_activo = True
publish_fail_count = 0
conectar_wifi() # Conectar una vez al inicio

while True:
    current_time = time()

    if touch_pin.value() == 1:
        if not modo_activo:
            oled.poweron(); conectar_wifi()
        modo_activo = True; last_touch_time = current_time
    
    if modo_activo:
        temp, pres, hum = bme.read_compensated_data()
        actualizar_pantalla(temp, hum, pres)
        
        if (current_time - last_publish_time) > ACTIVE_PUBLISH_INTERVAL_SEC:
            if publicar_datos(temp, hum, pres):
                last_publish_time = current_time
                publish_fail_count = 0 # Éxito, reseteamos contador de fallos
            else:
                publish_fail_count += 1 # Fallo, incrementamos contador

        if (current_time - last_touch_time) > SCREEN_TIMEOUT_SEC:
            modo_activo = False
            oled.poweroff()
            if wlan.isconnected(): wlan.disconnect() # Desconectar pero no apagar radio

        sleep_ms(200)

    else: # Modo de bajo consumo (CPU lenta, sin pantalla)
        if (current_time - last_publish_time) >= (PUBLISH_INTERVAL_MIN * 60):
            print("Despertar programado para publicar...")
            conectar_wifi() # Asegurar conexión
            temp, pres, hum = bme.read_compensated_data()
            if publicar_datos(temp, hum, pres):
                last_publish_time = current_time
                publish_fail_count = 0
            else:
                publish_fail_count += 1
            if wlan.isconnected(): wlan.disconnect()

        # Comprobación de reinicio por fallos
        if publish_fail_count >= MAX_PUBLISH_FAILS:
            print(f"Han fallado {MAX_PUBLISH_FAILS} publicaciones seguidas. Reiniciando sistema...")
            reset()

        sleep_ms(1000)