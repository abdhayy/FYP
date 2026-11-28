#include <WiFi.h>
#include <PubSubClient.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Wire.h>
#include <OneWire.h>
#include <DallasTemperature.h>

// --- TETAPAN DS18B20 ---
#define ONE_WIRE_BUS_1 4 // Sensor Bed
#define ONE_WIRE_BUS_2 5 // Sensor Nozzle

OneWire oneWire1(ONE_WIRE_BUS_1);
DallasTemperature sensor1(&oneWire1);
OneWire oneWire2(ONE_WIRE_BUS_2);
DallasTemperature sensor2(&oneWire2);

// --- TETAPAN PIN I2C DUA BUS ---
#define SDA_NOZZLE 21
#define SCL_NOZZLE 22

#define SDA_BED 18
#define SCL_BED 19

// --- TETAPAN WI-FI & MQTT ---
char ssid[] = "ainaa izzati";
const char* password = "12345678";
const char* mqtt_server = "broker.hivemq.com";

WiFiClient espClient;
PubSubClient client(espClient);

// Objek 2 Bus I2C Berasingan
TwoWire I2C_Nozzle = TwoWire(0);
TwoWire I2C_Bed    = TwoWire(1);

// Objek 2 MPU6050
Adafruit_MPU6050 mpu_nozzle;
Adafruit_MPU6050 mpu_bed;

unsigned long lastSensorsTime = 0;
unsigned long lastTempTime = 0;
const long sensorInterval = 20;  // 50Hz Sampling Rate
const long tempInterval = 1000;  // 1Hz Suhu

float temp1 = 0.0;
float temp2 = 0.0;

void setup_wifi() {
  delay(10);
  Serial.print("Connecting Wi-Fi: ");
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWi-Fi Connected!");
}

void reconnect() {
  while (!client.connected()) {
    Serial.print("Connecting MQTT...");
    if (client.connect("ESP32_Ender3_Client_Ainaa")) {
      Serial.println("Connected!");
    } else {
      delay(5000);
    }
  }
}

void setup() {
  Serial.begin(115200);

  // Inisialisasi Bus I2C
  I2C_Nozzle.begin(SDA_NOZZLE, SCL_NOZZLE, 400000);
  I2C_Bed.begin(SDA_BED, SCL_BED, 400000);

  setup_wifi();
  client.setServer(mqtt_server, 1883);

  // MEMBESARKAN BUFFER MQTT UNTUK CELEK KAN PAYLOAD BESAR
  client.setBufferSize(2048);

  // MPU Nozzle
  if (!mpu_nozzle.begin(0x68, &I2C_Nozzle)) {
    Serial.println("Gagal detect MPU Nozzle (Bus 0)!");
  } else {
    Serial.println("MPU Nozzle Ready!");
    mpu_nozzle.setAccelerometerRange(MPU6050_RANGE_8_G);
  }

  // MPU Bed
  if (!mpu_bed.begin(0x68, &I2C_Bed)) {
    Serial.println("Gagal detect MPU Bed (Bus 1)!");
  } else {
    Serial.println("MPU Bed Ready!");
    mpu_bed.setAccelerometerRange(MPU6050_RANGE_8_G);
  }

  sensor1.begin();
  sensor2.begin();
}

void loop() {
  if (!client.connected()) {
    reconnect();
  }
  client.loop();

  unsigned long currentMillis = millis();

  // Update Suhu (1s)
  if (currentMillis - lastTempTime >= tempInterval) {
    lastTempTime = currentMillis;
    sensor1.requestTemperatures();
    sensor2.requestTemperatures();
    temp1 = sensor1.getTempCByIndex(0);
    temp2 = sensor2.getTempCByIndex(0);
  }

  // Update MPU Nozzle & Bed (20ms / 50Hz)
  if (currentMillis - lastSensorsTime >= sensorInterval) {
    lastSensorsTime = currentMillis;

    sensors_event_t a_n, g_n, t_n;
    sensors_event_t a_b, g_b, t_b;

    mpu_nozzle.getEvent(&a_n, &g_n, &t_n);
    mpu_bed.getEvent(&a_b, &g_b, &t_b);

    char buffer[350];
    snprintf(buffer, sizeof(buffer), 
             "{\"nx\":%.2f,\"ny\":%.2f,\"nz\":%.2f,\"bx\":%.2f,\"by\":%.2f,\"bz\":%.2f,\"temp1\":%.2f,\"temp2\":%.2f}", 
             a_n.acceleration.x, a_n.acceleration.y, a_n.acceleration.z,
             a_b.acceleration.x, a_b.acceleration.y, a_b.acceleration.z,
             temp1, temp2);

    client.publish("ainaa/ender3/vibration", buffer);
  }
}
