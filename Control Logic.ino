#include <Servo.h>

// ===== 모터 핀 설정 (전진 전용 2핀) =====
const int motorA1 = 6;   // PWM
const int motorA2 = 9;   // LOW (전진 고정)
const int motorB1 = 6;   // PWM (같은 핀 증폭해서 사용)
const int motorB2 = 9;   // LOW

// ===== LED 핀 =====
const int ledPin = 5;

// ===== 서보 핀 =====
Servo servoUpDown;
Servo servoLeft;
Servo servoRight;

const int servoUpDownPin = 4;
const int servoLeftPin   = 12;
const int servoRightPin  = 8;

// ===== 현재 상태 변수 =====
int curSpeed = 0;
int curSteer = 90;

// ===== 객체 탐지 플래그 (0: 없음, 1: 있음) =====
int objectDetected = 0;

// ===== 모터 속도 세팅 =====
void setWheelSpeed(int pwm) {
  if (pwm < 0) pwm = 0;
  if (pwm > 255) pwm = 255;

  analogWrite(motorA1, pwm);
  analogWrite(motorA2, 0);
  analogWrite(motorB1, pwm);
  analogWrite(motorB2, 0);
}

// ===== 시나리오 적용 함수 =====
void applyScenario(int speed, int steer) {

  int upAngle   = 115;  // 상하 기본 각도
  int leftAngle = 90;   // 좌 기본 각도
  int rightAngle= 90;   // 우 기본 각도
  int ledBright = 0;
  int wheelPWM  = 0;

  // ===== 값 검증 =====
  if (speed < 0 || speed > 100 || steer < 0 || steer > 180) {
    Serial.println("Invalid value");
    return;
  }

  // ===== LED 밝기 계산 =====
  ledBright = speed * 2.55;  // 0~255 변환

  // ===== 바퀴 속도 계산 =====
  if (speed == 0) {
    wheelPWM = 0;  // 완전 정지
  }
  else if (speed <= 29) {
    wheelPWM = 130;  // 저속 고정
  }
  else {
    wheelPWM = 130 + (speed - 30) * 1.78;  // 점진 증가
  }

  // ===== 단순 3단 조향 =====
  if (steer < 90) {
    // 좌회전
    leftAngle  = 135;
    rightAngle = 90;
  }
  else if (steer > 90) {
    // 우회전
    leftAngle  = 90;
    rightAngle = 45;
  }
  else {
    // 직진
    leftAngle  = 90;
    rightAngle = 90;
  }

  // ===== 상하 각도(속도 기반) =====
  if (speed <= 30) {
    upAngle = 115;
  } 
  else if (speed >= 80) {
    upAngle = 75;
  }
  else {
    upAngle = 115 - (speed - 30) * 0.8;
  }

  // 라즈베리파이에서 넘어온 객체탐지값이 1이면 upAngle을 115로 강제 설정
  if (objectDetected == 1) {
    upAngle = 115;
  }

  // ===== 실제 반영 =====
  servoUpDown.write(upAngle);
  servoLeft.write(leftAngle);
  servoRight.write(rightAngle);
  analogWrite(ledPin, ledBright);
  setWheelSpeed(wheelPWM);

}

void setup() {
  Serial.begin(9600);   // USB 시리얼 (라즈베리파이와 통신)

  // 모터 핀 설정
  pinMode(motorA1, OUTPUT);
  pinMode(motorA2, OUTPUT);
  pinMode(motorB1, OUTPUT);
  pinMode(motorB2, OUTPUT);
  pinMode(ledPin, OUTPUT);

  // 서보 세팅
  servoUpDown.attach(servoUpDownPin);
  servoLeft.attach(servoLeftPin);
  servoRight.attach(servoRightPin);

  // ===== 초기값 강제 적용 =====
  servoUpDown.write(115);
  servoLeft.write(90);
  servoRight.write(90);
  analogWrite(ledPin, 0);
  setWheelSpeed(0);

}

void loop() {

  // 라즈베리파이에서 "속도,각도,객체탐지" 형태 입력
  if (Serial.available()) {

    String line = Serial.readStringUntil('\n');
    line.trim();

    if (line.length() == 0) return;

    // 콤마 위치 찾기
    int firstComma  = line.indexOf(',');
    if (firstComma == -1) {
      return;
    }

    int secondComma = line.indexOf(',', firstComma + 1);

    String speedStr = line.substring(0, firstComma);
    String steerStr;
    String objStr;
    
    int speed = 0;
    int steer = 90;
    int obj   = 0;

    if (secondComma == -1) {
      // "speed,steer" 형식만 온 경우 (객체탐지 정보 없음 → 0으로 간주)
      steerStr = line.substring(firstComma + 1);
      speed = speedStr.toInt();
      steer = steerStr.toInt();
      obj   = 0;
    } else {
      // "speed,steer,obj" 형식
      steerStr = line.substring(firstComma + 1, secondComma);
      objStr   = line.substring(secondComma + 1);

      speed = speedStr.toInt();
      steer = steerStr.toInt();
      obj   = objStr.toInt();
    }

    // 현재 값 저장
    curSpeed       = speed;
    curSteer       = steer;
    objectDetected = (obj != 0) ? 1 : 0;

    // 시나리오 적용
    applyScenario(curSpeed, curSteer);
  }
}
