#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include <Servo.h>

// Replace with the same Wi-Fi network used by the Django laptop.
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

ESP8266WebServer server(80);

const uint8_t SERVO_COUNT = 5;
const uint8_t SERVO_PINS[SERVO_COUNT] = {D1, D2, D5, D6, D7};
// Software accepts the SG90 nominal 0-180 degree command range.
// Physical linkage may bind before either endpoint: calibrate off-hand first.
const int MIN_ANGLE = 0;
const int MAX_ANGLE = 180;
const int HOME_ANGLE = 90;

Servo servos[SERVO_COUNT];
int currentAngle[SERVO_COUNT] = {90, 90, 90, 90, 90};
int targetAngle[SERVO_COUNT] = {90, 90, 90, 90, 90};
int movementSpeed[SERVO_COUNT] = {30, 30, 30, 30, 30};  // per-servo delay profile, 15-100
bool emergencyStopped = false;
unsigned long lastMovementMs[SERVO_COUNT] = {0, 0, 0, 0, 0};

bool isMoving() {
  for (uint8_t i = 0; i < SERVO_COUNT; i++) {
    if (currentAngle[i] != targetAngle[i]) return true;
  }
  return false;
}

void sendJson(int code, const String& body) {
  server.send(code, "application/json", body);
}

void handleHealth() {
  String body = "{";
  body += "\"status\":\"ok\",\"board\":\"ESP8266\",\"wifi_connected\":";
  body += (WiFi.status() == WL_CONNECTED) ? "true" : "false";
  body += ",\"moving\":";
  body += isMoving() ? "true" : "false";
  body += ",\"emergency_stopped\":";
  body += emergencyStopped ? "true" : "false";
  body += ",\"servos\":[";
  for (uint8_t i = 0; i < SERVO_COUNT; i++) {
    body += String(currentAngle[i]);
    if (i + 1 < SERVO_COUNT) body += ",";
  }
  body += "]}";
  sendJson(200, body);
}

void handleServo() {
  if (emergencyStopped) {
    sendJson(423, "{\"error\":\"Emergency stop active\"}");
    return;
  }
  if (!server.hasArg("id") || !server.hasArg("angle")) {
    sendJson(400, "{\"error\":\"id and angle are required\"}");
    return;
  }
  int id = server.arg("id").toInt();
  int angle = server.arg("angle").toInt();
  int speed = server.hasArg("speed") ? server.arg("speed").toInt() : 30;
  if (id < 1 || id > SERVO_COUNT) {
    sendJson(400, "{\"error\":\"Servo ID must be 1-5\"}");
    return;
  }
  if (angle < MIN_ANGLE || angle > MAX_ANGLE) {
    sendJson(400, "{\"error\":\"Angle outside calibrated limits\"}");
    return;
  }
  if (speed < 15 || speed > 100) {
    sendJson(400, "{\"error\":\"Speed must be 15-100\"}");
    return;
  }
  movementSpeed[id - 1] = speed;
  targetAngle[id - 1] = angle;
  String body = "{\"status\":\"accepted\",\"servo_id\":" + String(id);
  body += ",\"target_angle\":" + String(angle) + "}";
  sendJson(200, body);
}

void handleBatch() {
  if (emergencyStopped) {
    sendJson(423, "{\"error\":\"Emergency stop active\"}");
    return;
  }

  int angles[SERVO_COUNT];
  int speeds[SERVO_COUNT];
  for (uint8_t i = 0; i < SERVO_COUNT; i++) {
    String suffix = String(i + 1);
    String idKey = "id" + suffix;
    String angleKey = "angle" + suffix;
    String speedKey = "speed" + suffix;
    if (!server.hasArg(idKey) || !server.hasArg(angleKey) || !server.hasArg(speedKey)) {
      sendJson(400, "{\"error\":\"Batch requires id, angle and speed for all five servos\"}");
      return;
    }
    int id = server.arg(idKey).toInt();
    angles[i] = server.arg(angleKey).toInt();
    speeds[i] = server.arg(speedKey).toInt();
    if (id != i + 1) {
      sendJson(400, "{\"error\":\"Batch servo IDs must be 1-5 in matching fields\"}");
      return;
    }
    if (angles[i] < MIN_ANGLE || angles[i] > MAX_ANGLE) {
      sendJson(400, "{\"error\":\"Batch angle outside calibrated limits\"}");
      return;
    }
    if (speeds[i] < 15 || speeds[i] > 100) {
      sendJson(400, "{\"error\":\"Batch speed must be 15-100\"}");
      return;
    }
  }

  // Apply only after all five commands have passed validation.
  for (uint8_t i = 0; i < SERVO_COUNT; i++) {
    targetAngle[i] = angles[i];
    movementSpeed[i] = speeds[i];
  }
  sendJson(200, "{\"status\":\"batch_accepted\",\"servos\":5}");
}

void handleHome() {
  if (emergencyStopped) {
    sendJson(423, "{\"error\":\"Emergency stop active\"}");
    return;
  }
  for (uint8_t i = 0; i < SERVO_COUNT; i++) targetAngle[i] = HOME_ANGLE;
  sendJson(200, "{\"status\":\"home_accepted\"}");
}

void handleStop() {
  emergencyStopped = true;
  for (uint8_t i = 0; i < SERVO_COUNT; i++) targetAngle[i] = currentAngle[i];
  sendJson(200, "{\"status\":\"emergency_stop_active\"}");
}

void handleResetStop() {
  emergencyStopped = false;
  sendJson(200, "{\"status\":\"emergency_stop_reset\"}");
}

void updateServos() {
  if (emergencyStopped) return;
  unsigned long now = millis();
  for (uint8_t i = 0; i < SERVO_COUNT; i++) {
    // The API speed field is a delay in ms/degree: 15 = faster, 100 = slower.
    int intervalMs = map(movementSpeed[i], 15, 100, 10, 60);
    if (now - lastMovementMs[i] < (unsigned long)intervalMs) continue;
    lastMovementMs[i] = now;
    if (currentAngle[i] < targetAngle[i]) currentAngle[i]++;
    else if (currentAngle[i] > targetAngle[i]) currentAngle[i]--;
    servos[i].write(currentAngle[i]);
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println("RehabFlex ESP8266 Command Firmware");

  for (uint8_t i = 0; i < SERVO_COUNT; i++) {
    servos[i].attach(SERVO_PINS[i], 500, 2400);
    servos[i].write(HOME_ANGLE);
  }

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  unsigned long startedAt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startedAt < 20000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("Wi-Fi connected");
    Serial.print("IP address: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("Wi-Fi not connected; check credentials and restart");
  }

  server.on("/health", HTTP_GET, handleHealth);
  server.on("/servo", HTTP_GET, handleServo);
  server.on("/batch", HTTP_GET, handleBatch);
  server.on("/home", HTTP_GET, handleHome);
  server.on("/stop", HTTP_GET, handleStop);
  server.on("/reset-stop", HTTP_GET, handleResetStop);
  server.onNotFound([]() { sendJson(404, "{\"error\":\"Endpoint not found\"}"); });
  server.begin();
  Serial.println("HTTP server started on port 80");
}

void loop() {
  server.handleClient();
  updateServos();
  yield();
}
