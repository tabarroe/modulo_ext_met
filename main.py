# main.py - MÓDULO EXTERIOR v9.2 (Versión Final Estable para Gist INA219)

from machine import Pin, I2C, reset
from time import sleep_ms, time
import network
import gc
from umqtt.simple import MQTTClient
import bme280
import ssd1306
import ina219      # La librería que encontraste en Gist
import urandom

# --- CONFIGURACIÓN ---
PIN_SCL_SENSORES = 22
PIN_SDA_SENSORES = 21
PIN_SCL_OLED = 19
PIN_SDA_OLED = 18
PIN_TOUCH = 4
OLED_WIDTH, OLED_HEIGHT = 128, 64

WIFI_SSID = 'MIWIFI_NPet'      # <-- ¡REVISA ESTO!
WIFI_PASSWORD = 'tpapCrdb' # <-- ¡REVISA ESTO!
MQTT_BROKER_IP = '192.168.1.184'
CLIENT_ID = f'esp32_exterior_final_{urandom.getrandbits(16)}'
TOPIC_BASE = 'estacion/exterior'

# --- PARÁMETROS ---
PUBLISH_INTERVAL_SEC = 60
ACTIVE_MODE_DURATION_SEC = 30
PAGE_SWAP_INTERVAL_SEC = 7
LOOP_DELAY_MS = 1000
MAX_PUBLISH_FAILS = 5
AVG_HISTORY_SIZE = 60

# --- INICIALIZACIÓN DE HARDWARE ---
i2c_sensores = I2C(0, scl=Pin(PIN_SCL_SENSORES), sda=Pin(PIN_SDA_SENSORES))
i2c_oled = I2C(1, scl=Pin(PIN_SCL_OLED), sda=Pin(PIN_SDA_OLED))
bme = bme280.BME280(i2c=i2c_sensores)
oled = ssd1306.SSD1306_I2C(OLED_WIDTH, OLED_HEIGHT, i2c_oled)
touch_pin = Pin(PIN_TOUCH, Pin.IN)
wlan = network.WLAN(network.STA_IF)

ina = None
try:
    # Inicialización simple, compatible con la librería de Gist
    ina = ina219.INA219(0.1, i2c_sensores)
    print("INA219 inicializado.")
except Exception as e:
    print(f"Error inicializando INA219: {e}")

# --- VARIABLES GLOBALES ---
current_history = []

# --- FUNCIONES ---
def conectar_wifi():
    if wlan.isconnected(): return True
    wlan.active(True); wlan.connect(WIFI_SSID, WIFI_PASSWORD)
    for _ in range(10):
        if wlan.isconnected(): print("Wi-Fi OK"); return True
        sleep_ms(1000)
    print("Fallo Wi-Fi"); return False

def publicar_todos_los_datos():
    if not conectar_wifi(): return False
    
    try:
        # Leemos todos los sensores justo antes de publicar para tener los datos más frescos
        temp, pres, hum = bme.read_compensated_data()
        voltaje, corriente_inst, avg_current = None, None, None
        if ina:
            voltaje = ina.voltage()
            corriente_inst = ina.current()
            if current_history:
                avg_current = sum(current_history) / len(current_history)

        client = MQTTClient(CLIENT_ID, MQTT_BROKER_IP)
        client.connect()
        
        client.publish(f'{TOPIC_BASE}/temperatura', f'{temp:.2f}'.encode(), retain=True)
        client.publish(f'{TOPIC_BASE}/humedad', f'{hum:.2f}'.encode(), retain=True)
        client.publish(f'{TOPIC_BASE}/presion', f'{pres:.0f}'.encode(), retain=True)
        
        if voltaje is not None:
            client.publish(f'{TOPIC_BASE}/voltaje', f'{voltaje:.2f}'.encode(), retain=True)
        if corriente_inst is not None:
            client.publish(f'{TOPIC_BASE}/corriente', f'{corriente_inst:.1f}'.encode(), retain=True)
        if avg_current is not None:
            client.publish(f'{TOPIC_BASE}/corriente_media', f'{avg_current:.1f}'.encode(), retain=True)
            
        client.publish(f'{TOPIC_BASE}/estado', b'online', retain=True)
        print("Publicación completa OK.")
        client.disconnect()
        return True
    except Exception as e:
        print(f"Error en publicación: {e}")
        return False

# --- LÓGICA PRINCIPAL ---
last_publish_time = 0; last_touch_time = 0; modo_activo = False
publish_fail_count = 0; display_page = 0; last_page_swap_time = 0

print("Iniciando Estación Meteorológica Exterior...")
oled.poweroff()

while True:
    current_time = time()
    
    # 1. Leer corriente para el historial en cada ciclo
    if ina:
        try:
            current_history.append(ina.current())
            if len(current_history) > AVG_HISTORY_SIZE:
                current_history.pop(0)
        except Exception:
            pass # Ignorar errores de lectura esporádicos

    # 2. Gestionar pantalla táctil
    if touch_pin.value() == 1:
        if not modo_activo:
            oled.poweron(); display_page = 0; last_page_swap_time = current_time
        modo_activo = True
        last_touch_time = current_time

    if modo_activo:
        if (current_time - last_page_swap_time) > PAGE_SWAP_INTERVAL_SEC:
            display_page = 1 - display_page
            last_page_swap_time = current_time
        
        oled.fill(0)
        try:
            if display_page == 0:
                temp, pres, hum = bme.read_compensated_data()
                oled.text("--- EXTERIOR ---", 5, 0)
                oled.text(f"Temp: {temp:.1f}C", 0, 20)
                oled.text(f"Hum:  {hum:.1f}%", 0, 35)
                oled.text(f"Pres: {pres:.0f}hPa", 0, 50)
            elif display_page == 1 and ina:
                oled.text("--- BATERIA ---", 10, 0)
                oled.text(f"V: {ina.voltage():.2f} V", 0, 20)
                if current_history:
                    avg_current = sum(current_history) / len(current_history)
                    oled.text(f"I-Med:{avg_current:.1f}mA", 0, 35)
            oled.show()
        except Exception as e:
            print(f"Error dibujando en pantalla: {e}")
            
        if (current_time - last_touch_time) > ACTIVE_MODE_DURATION_SEC:
            modo_activo = False
            oled.poweroff()

    # 3. Gestionar publicación periódica
    if (current_time - last_publish_time) >= PUBLISH_INTERVAL_SEC:
        print("Iniciando publicación programada...")
        if publicar_todos_los_datos():
            last_publish_time = current_time
            publish_fail_count = 0
        else:
            publish_fail_count += 1

    # 4. Gestionar reinicio por fallos
    if publish_fail_count >= MAX_PUBLISH_FAILS:
        print("Demasiados fallos, reiniciando..."); reset()

    # 5. Pausa y limpieza de memoria
    gc.collect()
    sleep_ms(LOOP_DELAY_MS)