// 目镜精密控制系统 - 串口启停控制
const int pulPin = 2;     // 脉冲引脚接PUL-
const int dirPin = 3;     // 方向引脚接DIR-
// 固定参数
const int STEPS_PER_REVOLUTION = 200;
const int MICROSTEPS = 16;
const int TOTAL_STEPS = 3200;
const float DEGREES_PER_SECOND = 18.0;
const int PULSE_DELAY = 1000000 / (DEGREES_PER_SECOND * TOTAL_STEPS / 360.0);
bool isRunning = false;
void setup() {
  pinMode(pulPin, OUTPUT);
  pinMode(dirPin, OUTPUT);
  digitalWrite(pulPin, LOW);
  digitalWrite(dirPin, HIGH);
  Serial.begin(9600); // 仅用于接收启停命令
}
void loop() {
  // 检查串口命令
  if (Serial.available() > 0) {
    char command = Serial.read();
    if (command == '1') {
      isRunning = true;  // 开始运行
    } else if (command == '0') {
      isRunning = false; // 停止运行
    }
  }
  // 根据运行状态产生脉冲
  if (isRunning) {
    digitalWrite(pulPin, HIGH);
    delayMicroseconds(5);
    digitalWrite(pulPin, LOW);
    delayMicroseconds(PULSE_DELAY);
  }
}