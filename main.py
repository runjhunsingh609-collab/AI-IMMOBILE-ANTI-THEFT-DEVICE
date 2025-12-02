#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <EEPROM.h> 
#include <RTClib.h> 

// --- PIN DEFINITIONS (Changed to byte) ---
const byte greenLedPin = 13;   
const byte orangeLedPin = 6;
const byte redLedPin = 9;
const byte buzzerPin = 12;      
const byte snoozeButtonPin = 8; 
const byte modePin = 7; 

// Sensors
const byte trigPin = 11;
const byte echoPin = 10;
const byte touchPin = 4;
const byte vibrationPin = 3; 

// --- ALARM STATES ---
#define STATE_SAFE 0
#define STATE_SUSPICIOUS 1      
#define STATE_CRITICAL 2        
#define STATE_ROUND_CHECK 4     
#define STATE_MAX_THREAT 9      
#define STATE_PRIORITY_1 5      
#define STATE_PRIORITY_2 6      
#define STATE_PRIORITY_3 7      
#define STATE_PRIORITY_4 8      

// --- UI STATES ---
#define UI_STATE_LOCKED 0
#define UI_STATE_MENU 1
#define UI_STATE_LOG_CASUAL 2   
#define UI_STATE_LOG_SENSITIVE 3 
#define UI_STATE_LOG_MODE 4 
#define UI_STATE_SET_TIME 5 
#define UI_STATE_SET_DATE 6 
#define UI_STATE_SET_RANGE 7 
#define UI_STATE_PIN_ENTRY 8    
#define UI_STATE_WRONG_PIN 9    
#define UI_STATE_SPLASH 10
#define UI_STATE_PIN_ENTRY_OLD 11
#define UI_STATE_PIN_ENTRY_NEW 12
#define UI_STATE_PIN_ENTRY_CONFIRM 13
#define UI_STATE_PIN_SAVED 14
#define UI_STATE_NO_MATCH 15
#define UI_STATE_WRONG_PIN_MENU 16
#define UI_STATE_SET_SLEEP 17 

byte currentUIState = UI_STATE_LOCKED; // int -> byte
byte lastUIState = 255; // -1 -> 255 for byte
const long uiTimeoutDuration = 15000; 

// --- MENU & LOG VIEWING ---
const byte menuSize = 13; 
byte menuCurrentIndex = 0; 
byte logViewIndex = 0; 

// --- PIN & WRONG PIN ---
byte pinEntry[4] = {0, 0, 0, 0};   // int -> byte
byte correctPIN[4] = {0, 0, 0, 0}; // int -> byte
byte newPIN[4] = {0, 0, 0, 0};     // int -> byte   
byte pinDigitIndex = 0;
byte pinCurrentDigit = 0;
unsigned long wrongPinStartTime = 0;
const long wrongPinDuration = 2000; 

// --- LOGBOOK STRUCTURES (Optimized) ---
struct LogEntry { 
  byte hour;      // int -> byte
  byte minute;    // int -> byte
  byte alarmType; 
  bool reset;    
  bool disconnected; 
};

struct ModeLogEntry { 
  byte hour;
  byte minute;
  bool fromCasual; 
};

LogEntry casualLog[5];
LogEntry sensitiveLog[5];
ModeLogEntry modeLog[5]; 

// RAM copies of log metadata
byte casualLogIndex = 0;    
byte casualLogCount = 0;    
byte sensitiveLogIndex = 0;
byte sensitiveLogCount = 0;
byte modeLogIndex = 0; 
byte modeLogCount = 0; 
int totalCasualEvents = 0;     // Keep int for total counts > 255
int totalSensitiveEvents = 0; 

// --- Active Log Tracking ---
int activeLogSlot = -1; 
int activeLogbook = 0;  

// --- CLOCK & DATE VARIABLES ---
byte clockHour = 10;
byte clockMinute = 30;
byte clockSecond = 0;
byte clockDay = 17;    
byte clockMonth = 11;  
const byte daysInMonth[13] = {0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};

// --- Setting State ---
byte settingStep = 0; 
byte settingValue = 0;
byte usRange = 20; 

// --- GLOBAL VARIABLES ---
byte currentAlarmState = STATE_SAFE;
byte lastAlarmState = STATE_SAFE;
#define MODE_CASUAL HIGH        
#define MODE_SENSITIVE LOW      
byte currentMode = MODE_SENSITIVE; 
byte lastMode = 255;
bool forceDisplayUpdate = false;            
bool isSystemLocked = true; 

// --- HYBRID SWITCH LOGIC ---
int lastSwitchState = -1; 

// --- STEALTH MODE ---
bool isStealthMode = false; 

// --- BUTTON VARIABLES ---
int lastButtonState = HIGH;
unsigned long buttonPressStartTime = 0;
bool ignoreRelease = false; 
bool buttonIsHeld = false;  

// --- TOUCH DEBOUNCE VARIABLES ---
unsigned long lastTouchDebounceTime = 0;
bool lastTouchReading = LOW;
bool touchActive = LOW; 
const long touchDebounceDelay = 25; 

// --- SLEEP MODE VARIABLES ---
unsigned long lastActivityTime = 0; 
long sleepTimeout = 10000; 
bool isScreenOff = false;               

// --- TIMERS ---
unsigned long splashStartTime = 0;
unsigned long lastSettingActivityTime = 0; 
const long settingTimeoutDuration = 5000; 

// --- EEPROM ADDRESSES ---
const int addrMode = 0;               
const int addrTotalCasual = 2;        
const int addrTotalSensitive = 4;     
const int addrCasualIndex = 6;        
const int addrCasualCount = 8;        
const int addrSensitiveIndex = 10;  
const int addrSensitiveCount = 12;  
const int addrModeLogIndex = 14; 
const int addrModeLogCount = 16; 
const int addrLockStatus = 18;        
const int addrPIN = 19;               
const int addrSleepTimeout = 23;      
const int addrSilentMode = 24;        
const int addrCasualLogbook = 25;     
const int addrSensitiveLogbook = 60; 
const int addrModeLogbook = 100;      

// --- STRIKE COUNTER VARIABLES ---
int vibrationStrikes = 0;
unsigned long lastStrikeTime = 0;
const int maxStrikes = 3;        
const long strikeResetTime = 5000; 

// --- TIMER VARIABLES ---
int lastSecondDisplayed = -1;
const long roundInterval = 900000;  
unsigned long lastRoundCheckTime = 0;
unsigned long lastBeepTime = 0;
bool isBeeping = false;

// --- INTERRUPT VARIABLES ---
volatile unsigned long lastVibrationTimestamp = 0;  

// --- OBJECTS ---
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 32
#define OLED_RESET -1
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// NEW RTC OBJECT
RTC_DS3231 rtc;

static const unsigned char PROGMEM lock_bmp[] = {
  0b00011000, 0b00111100, 0b01100110, 0b01100110,
  0b01111110, 0b01111110, 0b01111110, 0b01111110
};

static const unsigned char PROGMEM doodle_bmp[] = {
  0x00, 0x18, 0x00, 
  0x00, 0x3C, 0x00,
  0x00, 0x7E, 0x00,
  0x01, 0xC3, 0x80, 
  0x03, 0x81, 0xC0,
  0x07, 0x00, 0xE0,
  0x0E, 0x00, 0x70,
  0x1C, 0x00, 0x38,
  0x38, 0x00, 0x1C,
  0x70, 0x00, 0x0E,
  0xE0, 0x00, 0x07,
  0xC0, 0x01, 0x03, 
  0xC0, 0x01, 0x03,
  0xE0, 0x00, 0x07,
  0x70, 0x00, 0x0E,
  0x38, 0x00, 0x1C,
  0x1C, 0x00, 0x38,
  0x0E, 0x00, 0x70,
  0x07, 0x00, 0xE0,
  0x03, 0x81, 0xC0,
  0x01, 0xC3, 0x80,
  0x00, 0x7E, 0x00,
  0x00, 0x3C, 0x00,
  0x00, 0x18, 0x00  
};

// --- FUNCTION PROTOTYPES ---
void uiTone(unsigned int freq, unsigned long duration);
void vibrationISR();
void loadLogsFromEEPROM();
void saveLogEntryToEEPROM(int logbook, int index);
void saveModeLogEntryToEEPROM(int index);
void setup();
void handleClock();
void loop();
void checkButton();
void handleMenuSelection();
void handlePanicReset();
void wakeUpScreen();
void logCasualEvent(byte alarmType);
void logSensitiveEvent(byte alarmType);
void logModeSwitchEvent(bool fromCasual);
void triggerAlarm(byte alarmType);
void handleBeeping();
void printFormattedTime(int h, int m);
void printFormattedDate(int d, int m);
const char* getThreatString(byte alarmType);
void updateOLED(const __FlashStringHelper* line1, const __FlashStringHelper* line2, boolean clear, boolean doDisplay);
void updateOLED_Snooze(int seconds);
void updateOLED_WrongPin();
void drawMenu();
void updateOutputs();
int readDistance();
void drawHeader();

// --- Helper Function for UI Sounds ---
void uiTone(unsigned int freq, unsigned long duration) {
  if (!isStealthMode) {
    tone(buzzerPin, freq, duration);
  }
}

void vibrationISR() {
  if (millis() - lastVibrationTimestamp > 50) { 
    lastVibrationTimestamp = millis();
  }
}

void loadLogsFromEEPROM() {
  EEPROM.get(addrTotalCasual, totalCasualEvents);
  EEPROM.get(addrTotalSensitive, totalSensitiveEvents);
  EEPROM.get(addrCasualIndex, casualLogIndex);
  EEPROM.get(addrCasualCount, casualLogCount);
  EEPROM.get(addrSensitiveIndex, sensitiveLogIndex);
  EEPROM.get(addrSensitiveCount, sensitiveLogCount);
  EEPROM.get(addrModeLogIndex, modeLogIndex); 
  EEPROM.get(addrModeLogCount, modeLogCount); 

  if (totalCasualEvents == -1) totalCasualEvents = 0;
  if (totalSensitiveEvents == -1) totalSensitiveEvents = 0;
  if (casualLogIndex == -1) casualLogIndex = 0;
  if (casualLogCount == -1) casualLogCount = 0;
  if (sensitiveLogIndex == -1) sensitiveLogIndex = 0;
  if (sensitiveLogCount == -1) sensitiveLogCount = 0;
  if (modeLogIndex == -1) modeLogIndex = 0; 
  if (modeLogCount == -1) modeLogCount = 0; 
  
  for (int i = 0; i < 5; i++) {
    EEPROM.get(addrCasualLogbook + (i * sizeof(LogEntry)), casualLog[i]);
    EEPROM.get(addrSensitiveLogbook + (i * sizeof(LogEntry)), sensitiveLog[i]);
    EEPROM.get(addrModeLogbook + (i * sizeof(ModeLogEntry)), modeLog[i]); 
    
    casualLog[i].disconnected = false; 
    sensitiveLog[i].disconnected = false;
  }

  if (casualLogCount > 0) {
    int lastCasualIndex = (casualLogIndex - 1 + 5) % 5;
    if (casualLog[lastCasualIndex].reset == false) {
      casualLog[lastCasualIndex].disconnected = true; 
    }
  }
  if (sensitiveLogCount > 0) {
    int lastSensitiveIndex = (sensitiveLogIndex - 1 + 5) % 5;
    if (sensitiveLog[lastSensitiveIndex].reset == false) {
      sensitiveLog[lastSensitiveIndex].disconnected = true; 
    }
  }
}

void saveLogEntryToEEPROM(int logbook, int index) {
  if (logbook == 1) { // Casual
    EEPROM.put(addrCasualLogbook + (index * sizeof(LogEntry)), casualLog[index]);
  } else { // Sensitive
    EEPROM.put(addrSensitiveLogbook + (index * sizeof(LogEntry)), sensitiveLog[index]);
  }
}

void saveModeLogEntryToEEPROM(int index) {
  EEPROM.put(addrModeLogbook + (index * sizeof(ModeLogEntry)), modeLog[index]);
}


void setup() {
  pinMode(greenLedPin, OUTPUT);
  pinMode(orangeLedPin, OUTPUT);
  pinMode(redLedPin, OUTPUT);
  pinMode(buzzerPin, OUTPUT);
  
  pinMode(snoozeButtonPin, INPUT_PULLUP);
  pinMode(modePin, INPUT_PULLUP); 
  pinMode(trigPin, OUTPUT);
  pinMode(echoPin, INPUT);
  pinMode(touchPin, INPUT);
  // --- FIX: Enable Pullup for Vibration ---
  pinMode(vibrationPin, INPUT_PULLUP); 
  attachInterrupt(digitalPinToInterrupt(vibrationPin), vibrationISR, FALLING);

  delay(500); 

  // --- RTC SETUP ---
  if (!rtc.begin()) {
    for(int i=0; i<5; i++) {
      digitalWrite(greenLedPin, HIGH); delay(100);
      digitalWrite(greenLedPin, LOW); delay(100);
    }
  }
  
  if (rtc.lostPower()) {
    rtc.adjust(DateTime(F(__DATE__), F(__TIME__)));
  }
  // ----------------

  // --- OLED SETUP ---
  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    while(true) {
      digitalWrite(greenLedPin, HIGH); delay(1000);
      digitalWrite(greenLedPin, LOW); delay(1000);
    }
  }
  
  loadLogsFromEEPROM();
  
  lastSwitchState = digitalRead(modePin);
  
  EEPROM.get(addrMode, currentMode);
  if (currentMode != MODE_CASUAL && currentMode != MODE_SENSITIVE) {
    currentMode = MODE_SENSITIVE; 
  }
  
  if (lastSwitchState == HIGH) currentMode = MODE_CASUAL;
  else currentMode = MODE_SENSITIVE;
  
  EEPROM.put(addrMode, currentMode);
  lastMode = currentMode; 

  byte lockStatus = EEPROM.read(addrLockStatus);
  if (lockStatus == 0) {
    isSystemLocked = false;
  } else {
    isSystemLocked = true;
    if (lockStatus != 1) { 
      EEPROM.write(addrLockStatus, 1);
    }
  }
  
  byte stealthStatus = EEPROM.read(addrSilentMode);
  if (stealthStatus == 1) {
    isStealthMode = true;
  } else {
    isStealthMode = false;
    if (stealthStatus != 0) EEPROM.write(addrSilentMode, 0); 
  }
  
  for(int i=0; i<4; i++) {
    correctPIN[i] = EEPROM.read(addrPIN + i);
    if (correctPIN[i] > 9) { 
      correctPIN[i] = 0;
      EEPROM.write(addrPIN + i, 0);
    }
  }

  sleepTimeout = EEPROM.read(addrSleepTimeout) * 1000L; 
  if (sleepTimeout < 10000 || sleepTimeout > 25000) {
    sleepTimeout = 10000; // Default 10s
    EEPROM.write(addrSleepTimeout, 10); 
  }

  for(int i=5; i>0; i--) {  
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 12);
    display.print(F("SYSTEM STARTING"));
    display.setCursor(0, 22);
    display.print(F("Arming in: "));
    display.print(i);
    display.print(F("s"));
    display.display();
    
    digitalWrite(greenLedPin, HIGH);  
    delay(250);
    digitalWrite(greenLedPin, LOW);
    delay(750);
  }
  
  currentAlarmState = STATE_SAFE;
  currentUIState = UI_STATE_LOCKED; 
  lastUIState = 255; 
  updateOutputs();
  lastRoundCheckTime = millis();
  lastActivityTime = millis();  
}

void handleClock() {
  DateTime now = rtc.now();

  if (now.second() != clockSecond) {
     clockSecond = now.second();
     clockMinute = now.minute();
     clockHour   = now.hour();
     clockDay    = now.day();
     clockMonth  = now.month();
     
     if (!isScreenOff && currentAlarmState == STATE_SAFE && currentUIState == UI_STATE_LOCKED) {
       forceDisplayUpdate = true; 
     }
  }
}

void loop() {
  handleClock(); 
  
  int switchState = digitalRead(modePin);
  if (switchState != lastSwitchState) {
    delay(50); // Debounce
    if (digitalRead(modePin) == switchState) { 
       lastSwitchState = switchState;
       
       if (switchState == HIGH) currentMode = MODE_CASUAL;
       else currentMode = MODE_SENSITIVE;
       
       forceDisplayUpdate = true;
    }
  }

  if (currentMode != lastMode) {
    logModeSwitchEvent(currentMode == MODE_SENSITIVE); 
    lastMode = currentMode;
    EEPROM.put(addrMode, currentMode); 
    lastVibrationTimestamp = 0; 
    vibrationStrikes = 0; 
    currentAlarmState = STATE_SAFE;
    forceDisplayUpdate = true;
  }

  if (currentUIState == UI_STATE_SPLASH && (millis() - splashStartTime > 2000)) {
    currentUIState = UI_STATE_MENU;
    menuCurrentIndex = 0; 
  }
  
  if ( (currentUIState == UI_STATE_WRONG_PIN || currentUIState == UI_STATE_WRONG_PIN_MENU || 
        currentUIState == UI_STATE_PIN_SAVED || currentUIState == UI_STATE_NO_MATCH) 
        && (millis() - wrongPinStartTime > wrongPinDuration) ) {
    
    if (currentUIState == UI_STATE_WRONG_PIN) {
      currentUIState = UI_STATE_LOCKED; 
    } else {
      currentUIState = UI_STATE_MENU; 
    }
    pinDigitIndex = 0; pinCurrentDigit = 0; 
  }

  if ( (currentUIState == UI_STATE_SET_TIME || currentUIState == UI_STATE_SET_DATE ||
        currentUIState == UI_STATE_SET_RANGE || currentUIState == UI_STATE_SET_SLEEP || 
        currentUIState == UI_STATE_PIN_ENTRY_OLD || 
        currentUIState == UI_STATE_PIN_ENTRY_NEW || currentUIState == UI_STATE_PIN_ENTRY_CONFIRM) &&
       (millis() - lastSettingActivityTime > settingTimeoutDuration) ) 
  {
    currentUIState = UI_STATE_MENU;
    menuCurrentIndex = 0; 
    forceDisplayUpdate = true;
  }
  
  if ( (currentUIState == UI_STATE_MENU || currentUIState == UI_STATE_LOG_CASUAL || 
        currentUIState == UI_STATE_LOG_SENSITIVE || currentUIState == UI_STATE_LOG_MODE ||
        currentUIState == UI_STATE_SET_TIME || currentUIState == UI_STATE_SET_DATE ||
        currentUIState == UI_STATE_SET_RANGE || currentUIState == UI_STATE_SET_SLEEP ||
        currentUIState == UI_STATE_SPLASH || currentUIState == UI_STATE_PIN_ENTRY || 
        currentUIState == UI_STATE_PIN_ENTRY_OLD || currentUIState == UI_STATE_PIN_ENTRY_NEW || 
        currentUIState == UI_STATE_PIN_ENTRY_CONFIRM || currentUIState == UI_STATE_WRONG_PIN || 
        currentUIState == UI_STATE_WRONG_PIN_MENU || currentUIState == UI_STATE_PIN_SAVED || 
        currentUIState == UI_STATE_NO_MATCH) && 
       (millis() - lastActivityTime > uiTimeoutDuration) ) {
    currentUIState = UI_STATE_LOCKED;
    menuCurrentIndex = 0; 
    logViewIndex = 0;
  }

  checkButton();

  int distance = readDistance();
  bool vibrationTriggered = (millis() - lastVibrationTimestamp < 100); 
  bool proxActive = (distance < usRange && distance > 0); 

  bool touchReading = digitalRead(touchPin);
  if (touchReading != lastTouchReading) {
    lastTouchDebounceTime = millis();
  }
  if ((millis() - lastTouchDebounceTime) > touchDebounceDelay) {
    if (touchReading != touchActive) {
      touchActive = touchReading; 
      if (touchActive) wakeUpScreen(); 
    }
  }
  lastTouchReading = touchReading;

  if (vibrationTriggered || proxActive) {
    wakeUpScreen();
  }

  bool vibrationConfirmed = false;
  if (vibrationTriggered) {
      lastVibrationTimestamp = 0; 
      if (currentMode == MODE_CASUAL) { 
        if (millis() - lastStrikeTime > strikeResetTime) vibrationStrikes = 0;  
        vibrationStrikes++;
        lastStrikeTime = millis();
        if (vibrationStrikes < maxStrikes && currentAlarmState == STATE_SAFE) {
          if (!isStealthMode) tone(buzzerPin, 2000, 100);
        }
        if (vibrationStrikes >= maxStrikes) {
          vibrationConfirmed = true;
        }
      }
  }
  
  if (vibrationStrikes > 0 && (millis() - lastStrikeTime > strikeResetTime)) {
      vibrationStrikes = 0;
  }

  switch (currentAlarmState) {
    
    case STATE_SAFE:
      if (millis() - lastActivityTime > sleepTimeout) { 
        if (!isScreenOff) {
          display.clearDisplay();
          display.display(); 
          isScreenOff = true;
        }
      } else {
        if (isScreenOff) {
          isScreenOff = false;
          forceDisplayUpdate = true;
        }
      }

      if (currentMode == MODE_CASUAL) {
        if (touchActive && vibrationConfirmed) triggerAlarm(STATE_CRITICAL); 
        else if (proxActive || touchActive || vibrationConfirmed) triggerAlarm(STATE_SUSPICIOUS); 
      } 
      else {
        if (touchActive && vibrationTriggered && proxActive) triggerAlarm(STATE_MAX_THREAT);
        else if (touchActive && vibrationTriggered) triggerAlarm(STATE_CRITICAL);
        else if (touchActive && proxActive) triggerAlarm(STATE_PRIORITY_1);
        else if (proxActive && vibrationTriggered) triggerAlarm(STATE_PRIORITY_2);
        else if (touchActive) triggerAlarm(STATE_PRIORITY_3);
        else if (proxActive) triggerAlarm(STATE_PRIORITY_4);
        else if (vibrationTriggered) triggerAlarm(STATE_PRIORITY_4); 
        else if (millis() - lastRoundCheckTime > roundInterval) {
           triggerAlarm(STATE_ROUND_CHECK); 
           lastBeepTime = millis();
        }
      }
      break;

    case STATE_SUSPICIOUS:  
      if (touchActive || vibrationConfirmed) {
        triggerAlarm(STATE_CRITICAL);
      }
      break;

    case STATE_PRIORITY_4: 
      if (touchActive && vibrationTriggered && proxActive) triggerAlarm(STATE_MAX_THREAT); 
      else if (touchActive && vibrationTriggered) triggerAlarm(STATE_CRITICAL); 
      else if (touchActive && proxActive) triggerAlarm(STATE_PRIORITY_1); 
      else if (proxActive && vibrationTriggered) triggerAlarm(STATE_PRIORITY_2); 
      else if (touchActive) triggerAlarm(STATE_PRIORITY_3); 
      break;

    case STATE_PRIORITY_3: 
      if (touchActive && vibrationTriggered && proxActive) triggerAlarm(STATE_MAX_THREAT); 
      else if (touchActive && vibrationTriggered) triggerAlarm(STATE_CRITICAL); 
      else if (touchActive && proxActive) triggerAlarm(STATE_PRIORITY_1); 
      break;

    case STATE_PRIORITY_2:  
      if (touchActive && vibrationTriggered && proxActive) triggerAlarm(STATE_MAX_THREAT); 
      else if (touchActive && vibrationTriggered) triggerAlarm(STATE_CRITICAL); 
      else if (touchActive) triggerAlarm(STATE_MAX_THREAT); 
      break;
      
    case STATE_PRIORITY_1: 
      if (touchActive && vibrationTriggered && proxActive) triggerAlarm(STATE_MAX_THREAT); 
      else if (touchActive && vibrationTriggered) triggerAlarm(STATE_CRITICAL); 
      break;
    
    case STATE_CRITICAL:  
      if (touchActive && vibrationTriggered && proxActive) {
         triggerAlarm(STATE_MAX_THREAT); 
      }
      break;

    case STATE_MAX_THREAT: 
      break;
      
    case STATE_ROUND_CHECK:
      if (touchActive && vibrationTriggered && proxActive) triggerAlarm(STATE_MAX_THREAT);
      else if (touchActive && vibrationTriggered) triggerAlarm(STATE_CRITICAL);
      else if (touchActive && proxActive) triggerAlarm(STATE_PRIORITY_1);
      else if (proxActive && vibrationTriggered) triggerAlarm(STATE_PRIORITY_2);
      else if (touchActive) triggerAlarm(STATE_PRIORITY_3);
      else if (proxActive || vibrationTriggered) triggerAlarm(STATE_PRIORITY_4);
      break;
  }
  
  if (currentAlarmState != lastAlarmState || currentUIState != lastUIState || currentMode != lastMode || forceDisplayUpdate) {
    
    forceDisplayUpdate = false; 
    
    if (currentAlarmState != STATE_SAFE) {
      if (lastAlarmState == STATE_SAFE) {
        if (currentUIState != UI_STATE_WRONG_PIN && currentUIState != UI_STATE_WRONG_PIN_MENU) { 
          currentUIState = UI_STATE_LOCKED; 
        }
        menuCurrentIndex = 0; 
        logViewIndex = 0;
      }
    } else {
      if (lastAlarmState != STATE_SAFE) {
        activeLogSlot = -1; 
        activeLogbook = 0;
      }
    }
    
    if (!isScreenOff) { 
      updateOutputs();
    }
    
    wakeUpScreen(); 
  }

  lastAlarmState = currentAlarmState;
  lastUIState = currentUIState;
  lastMode = currentMode; 
  
  handleBeeping();
  delay(10); 
}

void checkButton() {
  if (currentUIState == UI_STATE_WRONG_PIN || currentUIState == UI_STATE_WRONG_PIN_MENU ||
      currentUIState == UI_STATE_PIN_SAVED || currentUIState == UI_STATE_NO_MATCH) return; 

  int reading = digitalRead(snoozeButtonPin);
  
  if (reading == LOW && currentAlarmState != STATE_SAFE) {
      handlePanicReset();
      delay(500); 
      return;
  }

  if (reading == LOW && !buttonIsHeld) { 
    buttonIsHeld = true;
    buttonPressStartTime = millis();
    wakeUpScreen(); 
  }

  if (reading == LOW && buttonIsHeld) {
    unsigned long pressDuration = millis() - buttonPressStartTime;

    if (currentUIState == UI_STATE_PIN_ENTRY || currentUIState == UI_STATE_PIN_ENTRY_OLD ||
        currentUIState == UI_STATE_PIN_ENTRY_NEW || currentUIState == UI_STATE_PIN_ENTRY_CONFIRM ||
        currentUIState == UI_STATE_SET_TIME || currentUIState == UI_STATE_SET_DATE || 
        currentUIState == UI_STATE_SET_RANGE || currentUIState == UI_STATE_SET_SLEEP) {
      lastSettingActivityTime = millis();
    }

    if (currentUIState == UI_STATE_LOCKED) {
      if (pressDuration > 1500 && !ignoreRelease) { 
        if (isSystemLocked) {
          currentUIState = UI_STATE_PIN_ENTRY; 
          pinDigitIndex = 0; pinCurrentDigit = 0;
          for(int i=0; i<4; i++) pinEntry[i] = 0;
          lastSettingActivityTime = millis(); 
        } else {
          currentUIState = UI_STATE_SPLASH; 
          splashStartTime = millis();
        }
        uiTone(1500, 100); 
        ignoreRelease = true; 
      }
    }
    else if (currentUIState == UI_STATE_MENU) {
      if (pressDuration > 1200 && !ignoreRelease) { 
        handleMenuSelection(); 
        ignoreRelease = true; 
      }
    }
    else if (currentUIState == UI_STATE_LOG_CASUAL || currentUIState == UI_STATE_LOG_SENSITIVE || currentUIState == UI_STATE_LOG_MODE) {
      if (pressDuration > 1200 && !ignoreRelease) {
        currentUIState = UI_STATE_MENU;
        logViewIndex = 0;
        uiTone(1500, 100); 
        ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_PIN_ENTRY) { 
      if (pressDuration > 1200 && !ignoreRelease) { 
        pinDigitIndex++; 
        pinCurrentDigit = 0; 
        
        if (pinDigitIndex == 4) { 
          bool pinCorrect = true;
          for(int i=0; i<4; i++) {
            if (pinEntry[i] != correctPIN[i]) pinCorrect = false;
          }
          
          if (pinCorrect) {
            currentUIState = UI_STATE_SPLASH; 
            splashStartTime = millis();
            pinDigitIndex = 0; 
            uiTone(2000, 100); delay(100); uiTone(2500, 100); 
          } else {
            currentUIState = UI_STATE_WRONG_PIN;
            wrongPinStartTime = millis();
            pinDigitIndex = 0; 
            for(int i=0; i<4; i++) pinEntry[i] = 0;
            tone(buzzerPin, 500, 500); 
          }
        } else {
          uiTone(1800, 50); 
        }
        forceDisplayUpdate = true;
        ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_PIN_ENTRY_OLD) { 
      if (pressDuration > 1200 && !ignoreRelease) { 
        pinDigitIndex++; 
        pinCurrentDigit = 0; 
        if (pinDigitIndex == 4) { 
          bool pinCorrect = true;
          for(int i=0; i<4; i++) {
            if (pinEntry[i] != correctPIN[i]) pinCorrect = false;
          }
          if (pinCorrect) {
            currentUIState = UI_STATE_PIN_ENTRY_NEW; 
            pinDigitIndex = 0; 
            for(int i=0; i<4; i++) pinEntry[i] = 0; 
            uiTone(2000, 100); 
          } else {
            currentUIState = UI_STATE_WRONG_PIN_MENU;
            wrongPinStartTime = millis();
            pinDigitIndex = 0; 
            for(int i=0; i<4; i++) pinEntry[i] = 0;
            tone(buzzerPin, 500, 500); 
          }
        } else { uiTone(1800, 50); } 
        forceDisplayUpdate = true; ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_PIN_ENTRY_NEW) { 
      if (pressDuration > 1200 && !ignoreRelease) { 
        pinDigitIndex++; 
        pinCurrentDigit = 0; 
        if (pinDigitIndex == 4) { 
          for(int i=0; i<4; i++) newPIN[i] = pinEntry[i]; 
          currentUIState = UI_STATE_PIN_ENTRY_CONFIRM; 
          pinDigitIndex = 0; 
          for(int i=0; i<4; i++) pinEntry[i] = 0; 
          uiTone(2000, 100); 
        } else { uiTone(1800, 50); } 
        forceDisplayUpdate = true; ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_PIN_ENTRY_CONFIRM) { 
      if (pressDuration > 1200 && !ignoreRelease) { 
        pinDigitIndex++; 
        pinCurrentDigit = 0; 
        if (pinDigitIndex == 4) { 
          bool pinMatch = true;
          for(int i=0; i<4; i++) {
            if (pinEntry[i] != newPIN[i]) pinMatch = false;
          }
          if (pinMatch) {
            for(int i=0; i<4; i++) {
              correctPIN[i] = newPIN[i]; 
              EEPROM.write(addrPIN + i, correctPIN[i]); 
            }
            currentUIState = UI_STATE_PIN_SAVED;
            wrongPinStartTime = millis(); 
            uiTone(2500, 150); 
          } else {
            currentUIState = UI_STATE_NO_MATCH;
            wrongPinStartTime = millis(); 
            tone(buzzerPin, 500, 500); 
          }
        } else { uiTone(1800, 50); } 
        forceDisplayUpdate = true; ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_SET_TIME) {
      if (pressDuration > 1200 && !ignoreRelease) {
        if (settingStep == 0) { 
          clockHour = settingValue;
          settingStep = 1; 
          settingValue = clockMinute;
          uiTone(1800, 50); 
        } else { 
          clockMinute = settingValue;
          // SAVE TO RTC
          DateTime now = rtc.now();
          rtc.adjust(DateTime(now.year(), clockMonth, clockDay, clockHour, clockMinute, 0));

          currentUIState = UI_STATE_MENU; 
          uiTone(2000, 100); 
        }
        forceDisplayUpdate = true;
        ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_SET_DATE) {
       if (pressDuration > 1200 && !ignoreRelease) {
        if (settingStep == 0) { 
          clockDay = settingValue;
          settingStep = 1; 
          settingValue = clockMonth;
          uiTone(1800, 50); 
        } else { 
          clockMonth = settingValue;
          // SAVE TO RTC
          DateTime now = rtc.now();
          rtc.adjust(DateTime(now.year(), clockMonth, clockDay, clockHour, clockMinute, now.second()));

          currentUIState = UI_STATE_MENU; 
          uiTone(2000, 100); 
        }
        forceDisplayUpdate = true;
        ignoreRelease = true;
      }
    }
    else if (currentUIState == UI_STATE_SET_RANGE) {
       if (pressDuration > 1200 && !ignoreRelease) {
          usRange = settingValue; 
          currentUIState = UI_STATE_MENU; 
          uiTone(2000, 100); 
          forceDisplayUpdate = true;
          ignoreRelease = true;
       }
    }
    else if (currentUIState == UI_STATE_SET_SLEEP) {
       if (pressDuration > 1200 && !ignoreRelease) {
          sleepTimeout = settingValue * 1000L;
          EEPROM.write(addrSleepTimeout, settingValue);
          currentUIState = UI_STATE_MENU; 
          uiTone(2000, 100); 
          forceDisplayUpdate = true;
          ignoreRelease = true;
       }
    }
  }

  if (reading == HIGH && buttonIsHeld) {
    buttonIsHeld = false;
    
    if (!ignoreRelease) {
      if (currentUIState == UI_STATE_PIN_ENTRY || currentUIState == UI_STATE_PIN_ENTRY_OLD ||
          currentUIState == UI_STATE_PIN_ENTRY_NEW || currentUIState == UI_STATE_PIN_ENTRY_CONFIRM ||
          currentUIState == UI_STATE_SET_TIME || currentUIState == UI_STATE_SET_DATE || 
          currentUIState == UI_STATE_SET_RANGE || currentUIState == UI_STATE_SET_SLEEP) {
        lastSettingActivityTime = millis();
      }

      if (currentUIState == UI_STATE_LOCKED || currentUIState == UI_STATE_SPLASH) {
        // Just woke screen
      }
      else if (currentUIState == UI_STATE_PIN_ENTRY || currentUIState == UI_STATE_PIN_ENTRY_OLD ||
               currentUIState == UI_STATE_PIN_ENTRY_NEW || currentUIState == UI_STATE_PIN_ENTRY_CONFIRM) {
        pinCurrentDigit = (pinCurrentDigit + 1) % 10; 
        pinEntry[pinDigitIndex] = pinCurrentDigit;
        uiTone(3000, 20); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_MENU) {
        menuCurrentIndex = (menuCurrentIndex + 1) % menuSize;
        uiTone(3500, 15); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_LOG_CASUAL && casualLogCount > 0) {
        logViewIndex = (logViewIndex + 1) % casualLogCount;
        uiTone(3500, 15); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_LOG_SENSITIVE && sensitiveLogCount > 0) {
        logViewIndex = (logViewIndex + 1) % sensitiveLogCount;
        uiTone(3500, 15); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_LOG_MODE && modeLogCount > 0) {
        logViewIndex = (logViewIndex + 1) % modeLogCount;
        uiTone(3500, 15); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_SET_TIME) {
        if (settingStep == 0) { 
          settingValue = (settingValue + 1) % 24; 
        } else { 
          settingValue = (settingValue + 1) % 60; 
        }
        uiTone(3000, 20); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_SET_DATE) {
        if (settingStep == 0) { 
          settingValue++; 
          if (settingValue > daysInMonth[clockMonth]) settingValue = 1;
          if (settingValue == 0) settingValue = 1;
        } else { 
          settingValue++; 
          if (settingValue > 12) settingValue = 1;
          if (settingValue == 0) settingValue = 1;
        }
        uiTone(3000, 20); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_SET_RANGE) {
        settingValue++; 
        if (settingValue > 50) settingValue = 5; 
        if (settingValue < 5) settingValue = 5; 
        uiTone(3000, 20); 
        forceDisplayUpdate = true;
      }
      else if (currentUIState == UI_STATE_SET_SLEEP) {
        settingValue++; 
        if (settingValue > 25) settingValue = 10; 
        if (settingValue < 10) settingValue = 10; 
        uiTone(3000, 20); 
        forceDisplayUpdate = true;
      }
    }
    
    ignoreRelease = false;
  }
}

void handleMenuSelection() {
  switch (menuCurrentIndex) {
    case 0: // View Casual Log
      currentUIState = UI_STATE_LOG_CASUAL;
      logViewIndex = 0;
      uiTone(2000, 50); 
      break;

    case 1: // View Sensitive Log
      currentUIState = UI_STATE_LOG_SENSITIVE;
      logViewIndex = 0;
      uiTone(2000, 50); 
      break;

    case 2: // View Mode Log
      currentUIState = UI_STATE_LOG_MODE;
      logViewIndex = 0;
      uiTone(2000, 50); 
      break;

    case 3: // Set Time
      currentUIState = UI_STATE_SET_TIME;
      settingStep = 0; 
      settingValue = clockHour;
      lastSettingActivityTime = millis(); // Start 5s timer
      uiTone(2000, 50); 
      break;

    case 4: // Set Date
      currentUIState = UI_STATE_SET_DATE;
      settingStep = 0; 
      settingValue = clockDay;
      lastSettingActivityTime = millis(); // Start 5s timer
      uiTone(2000, 50); 
      break;
      
    case 5: // Set Range
      currentUIState = UI_STATE_SET_RANGE;
      settingValue = usRange; 
      lastSettingActivityTime = millis(); // Start 5s timer
      uiTone(2000, 50); 
      break;

    case 6: // Set Timeout
      currentUIState = UI_STATE_SET_SLEEP;
      settingValue = sleepTimeout / 1000;
      lastSettingActivityTime = millis(); // Start 5s timer
      uiTone(2000, 50); 
      break;

    case 7: // Change PIN
      currentUIState = UI_STATE_PIN_ENTRY_OLD;
      pinDigitIndex = 0; pinCurrentDigit = 0;
      for(int i=0; i<4; i++) pinEntry[i] = 0;
      lastSettingActivityTime = millis(); // Start 5s timer
      uiTone(2000, 50); 
      break;

    case 8: // Toggle Lock
      isSystemLocked = !isSystemLocked; // Flip the boolean
      EEPROM.write(addrLockStatus, (byte)isSystemLocked);
      uiTone(2200, 100); 
      forceDisplayUpdate = true; 
      break;

    case 9: // Clear All Logs
      totalCasualEvents = 0;
      totalSensitiveEvents = 0;
      casualLogCount = 0;
      sensitiveLogCount = 0;
      casualLogIndex = 0;
      sensitiveLogIndex = 0;
      modeLogCount = 0;
      modeLogIndex = 0;
      
      for(int i=0; i<5; i++) {
        casualLog[i] = {0,0,0,false,false}; 
        sensitiveLog[i] = {0,0,0,false,false}; 
        modeLog[i] = {0,0,false};
      }
      
      EEPROM.put(addrTotalCasual, 0); 
      EEPROM.put(addrTotalSensitive, 0); 
      EEPROM.put(addrCasualIndex, 0);
      EEPROM.put(addrCasualCount, 0);
      EEPROM.put(addrSensitiveIndex, 0);
      EEPROM.put(addrSensitiveCount, 0);
      EEPROM.put(addrModeLogIndex, 0);
      EEPROM.put(addrModeLogCount, 0);
      for (int i = 0; i < 5; i++) {
        saveLogEntryToEEPROM(1, i);
        saveLogEntryToEEPROM(2, i);
        saveModeLogEntryToEEPROM(i);
      }
      
      display.clearDisplay();
      drawHeader();
      display.setTextColor(SSD1306_WHITE); 
      display.setTextSize(2);
      display.setCursor(22, 12); 
      display.println(F("CLEARED"));
      display.display();
      uiTone(2000, 500); 
      delay(1000);
      
      display.setTextSize(1);
      forceDisplayUpdate = true; 
      break;

    case 10: // Lock Screen
      currentUIState = UI_STATE_LOCKED;
      menuCurrentIndex = 0; 
      uiTone(1500, 100); 
      break;
    
    case 11: // Stealth Mode (Restored)
      isStealthMode = !isStealthMode;
      EEPROM.write(addrSilentMode, (byte)isStealthMode);
      if (!isStealthMode) uiTone(2000, 100); 
      forceDisplayUpdate = true;
      break;

    case 12: // Toggle Mode via Software
      if (currentMode == MODE_CASUAL) currentMode = MODE_SENSITIVE;
      else currentMode = MODE_CASUAL;
      
      uiTone(2000, 100);
      break;
  }
}


// --- RESTORED MISSING FUNCTIONS ---

void handlePanicReset() {
    wakeUpScreen();

    if (activeLogSlot != -1) {
      if (activeLogbook == 1) { // Casual
        casualLog[activeLogSlot].reset = true;
        saveLogEntryToEEPROM(1, activeLogSlot); 
      } else if (activeLogbook == 2) { // Sensitive
        sensitiveLog[activeLogSlot].reset = true;
        saveLogEntryToEEPROM(2, activeLogSlot); 
      }
      activeLogSlot = -1; 
      activeLogbook = 0;
    }
    
    currentAlarmState = STATE_SAFE;
    
    if (currentUIState != UI_STATE_WRONG_PIN && currentUIState != UI_STATE_WRONG_PIN_MENU) {
      currentUIState = UI_STATE_LOCKED;
    }
    
    menuCurrentIndex = 0; 
    logViewIndex = 0;
    lastRoundCheckTime = millis();  
    lastVibrationTimestamp = 0; 
    vibrationStrikes = 0; 
}

void wakeUpScreen() {
  lastActivityTime = millis(); 
  if (isScreenOff) {
    isScreenOff = false;
    forceDisplayUpdate = true;
  }
}

void logCasualEvent(byte alarmType) {
  activeLogSlot = casualLogIndex; 
  activeLogbook = 1; 
  
  casualLog[activeLogSlot].hour = clockHour;
  casualLog[activeLogSlot].minute = clockMinute;
  casualLog[activeLogSlot].alarmType = alarmType;
  casualLog[activeLogSlot].reset = false; 
  casualLog[activeLogSlot].disconnected = false; 
  
  saveLogEntryToEEPROM(1, activeLogSlot); 
  
  casualLogIndex = (casualLogIndex + 1) % 5; 
  if (casualLogCount < 5) casualLogCount++;  
  totalCasualEvents++;
  
  EEPROM.put(addrCasualIndex, casualLogIndex);
  EEPROM.put(addrCasualCount, casualLogCount);
  EEPROM.put(addrTotalCasual, totalCasualEvents);
}

void logSensitiveEvent(byte alarmType) {
  activeLogSlot = sensitiveLogIndex; 
  activeLogbook = 2; 
  
  sensitiveLog[activeLogSlot].hour = clockHour;
  sensitiveLog[activeLogSlot].minute = clockMinute;
  sensitiveLog[activeLogSlot].alarmType = alarmType;
  sensitiveLog[activeLogSlot].reset = false; 
  sensitiveLog[activeLogSlot].disconnected = false; 
  
  saveLogEntryToEEPROM(2, activeLogSlot); 
  
  sensitiveLogIndex = (sensitiveLogIndex + 1) % 5; 
  if (sensitiveLogCount < 5) sensitiveLogCount++;
  totalSensitiveEvents++;
  
  EEPROM.put(addrSensitiveIndex, sensitiveLogIndex);
  EEPROM.put(addrSensitiveCount, sensitiveLogCount);
  EEPROM.put(addrTotalSensitive, totalSensitiveEvents);
}

void logModeSwitchEvent(bool fromCasual) {
  int slot = modeLogIndex;
  modeLog[slot].hour = clockHour;
  modeLog[slot].minute = clockMinute;
  modeLog[slot].fromCasual = fromCasual;

  saveModeLogEntryToEEPROM(slot); // Save to EEPROM
  
  modeLogIndex = (modeLogIndex + 1) % 5;
  if (modeLogCount < 5) modeLogCount++;
  
  EEPROM.put(addrModeLogIndex, modeLogIndex);
  EEPROM.put(addrModeLogCount, modeLogCount);
}

void triggerAlarm(byte alarmType) {
  bool isNewStateLoggable = (alarmType == STATE_CRITICAL || alarmType >= STATE_PRIORITY_1);

  if (isNewStateLoggable && activeLogSlot == -1) {
    if (currentMode == MODE_CASUAL) {
      logCasualEvent(alarmType);
    } else {
      logSensitiveEvent(alarmType);
    }
  } 
  else if (isNewStateLoggable && activeLogSlot != -1) {
    bool isHigher = false;
    if (alarmType == STATE_MAX_THREAT) isHigher = true; 
    
    byte currentLoggedAlarm;
    if (activeLogbook == 1) currentLoggedAlarm = casualLog[activeLogSlot].alarmType;
    else currentLoggedAlarm = sensitiveLog[activeLogSlot].alarmType;

    if (alarmType < currentLoggedAlarm) isHigher = true;

    if (isHigher) {
      if (activeLogbook == 1) {
        casualLog[activeLogSlot].alarmType = alarmType;
        saveLogEntryToEEPROM(1, activeLogSlot); 
      } else {
        sensitiveLog[activeLogSlot].alarmType = alarmType;
        saveLogEntryToEEPROM(2, activeLogSlot); 
      }
    }
  }

  if (currentAlarmState == STATE_SAFE || currentAlarmState == STATE_SUSPICIOUS) {
      currentAlarmState = alarmType;
      wakeUpScreen();
      return;
  }
  
  if (currentAlarmState >= STATE_PRIORITY_1 && currentAlarmState <= STATE_PRIORITY_4) {
    if (alarmType == STATE_MAX_THREAT || alarmType == STATE_CRITICAL) {
      currentAlarmState = alarmType;
      wakeUpScreen();
    }
    else if (alarmType >= STATE_PRIORITY_1 && alarmType < currentAlarmState) {
      currentAlarmState = alarmType;
      wakeUpScreen();
    }
    return;
  }
  
  if (currentAlarmState == STATE_CRITICAL && alarmType == STATE_MAX_THREAT) {
    currentAlarmState = alarmType;
    wakeUpScreen();
  }
}

void handleBeeping() {  
  long interval = 0;
  if (currentAlarmState == STATE_ROUND_CHECK) interval = 1000;   
  else if (currentAlarmState == STATE_PRIORITY_1) interval = 50; 
  else if (currentAlarmState == STATE_PRIORITY_2) interval = 150; // ADDED THIS BACK
  else if (currentAlarmState == STATE_PRIORITY_3) interval = 300; 
  else if (currentAlarmState == STATE_PRIORITY_4) interval = 800; 
  
  if (interval > 0) {
    if (millis() - lastBeepTime > interval) {
      isBeeping = !isBeeping;
      if (isBeeping) {
         // Direct check to ensure sound plays if not muted
         if (!isStealthMode) tone(buzzerPin, 1000);
      }
      else {
         noTone(buzzerPin);
      }
      lastBeepTime = millis();
    }
  } 
  else if (currentAlarmState == STATE_CRITICAL || currentAlarmState == STATE_MAX_THREAT) {
    // Continuous
  }
  else {
    if (isBeeping) {
       noTone(buzzerPin);
       isBeeping = false;
    }
  }
}

void printFormattedTime(int h, int m) {
  if (h < 10) display.print(F("0"));
  display.print(h);
  display.print(F(":"));
  if (m < 10) display.print(F("0"));
  display.print(m);
}

void printFormattedDate(int d, int m) {
  if (d < 10) display.print(F("0"));
  display.print(d);
  display.print(F("/"));
  if (m < 10) display.print(F("0"));
  display.print(m);
}

// --- END RESTORED FUNCTIONS ---

const char* getThreatString(byte alarmType) {
  switch (alarmType) {
    case STATE_CRITICAL: return "@c";
    case STATE_MAX_THREAT: return "@m";
    case STATE_PRIORITY_1: return "@p1";
    case STATE_PRIORITY_2: return "@p2";
    case STATE_PRIORITY_3: return "@p3";
    case STATE_PRIORITY_4: return "@p4";
    default: return "@?";
  }
}

void updateOLED(const __FlashStringHelper* line1, const __FlashStringHelper* line2, boolean clear, boolean doDisplay) {
  if (isScreenOff) return; 
  if (clear) display.clearDisplay();
  display.setTextSize(1);
  drawHeader();
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 12); 
  display.print(line1);
  display.setCursor(0, 22); 
  display.print(line2);
  if (doDisplay) display.display();
}

void updateOLED_Snooze(int seconds) {
  // This function is no longer called
}

void updateOLED_WrongPin() { 
  if (isScreenOff) return;
  display.clearDisplay();
  display.setTextSize(1);
  drawHeader();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(2);
  display.setCursor(10, 14);
  display.print(F("WRONG PIN"));
  display.setTextSize(1);
  display.display();
}

void drawMenu() {
  display.clearDisplay();
  drawHeader();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1);
  
  const __FlashStringHelper* line1 = F("");
  const __FlashStringHelper* line2 = F("");
  const __FlashStringHelper* lockStatus = (isSystemLocked) ? F("Lock: ON") : F("Lock: OFF"); 
  const __FlashStringHelper* stealthStatus = (isStealthMode) ? F("Mute: ON") : F("Mute: OFF"); 
  const __FlashStringHelper* modeStatus = (currentMode == MODE_CASUAL) ? F("Mode: Cas") : F("Mode: Sen");

  switch (menuCurrentIndex) {
    case 0: 
      line1 = F("> Casual Log");
      line2 = F("  Sensitive Log");
      break;
    case 1: 
      line1 = F("  Casual Log");
      line2 = F("> Sensitive Log");
      break;
    case 2: 
      line1 = F("  Sensitive Log");
      line2 = F("> Mode Log");
      break;
    case 3: 
      line1 = F("  Mode Log");
      line2 = F("> Set Time");
      break;
    case 4: 
      line1 = F("  Set Time");
      line2 = F("> Set Date");
      break;
    case 5: 
      line1 = F("  Set Date");
      line2 = F("> Set Range");
      break;
    case 6: 
      line1 = F("  Set Range"); 
      line2 = F("> Set Timeout");
      break;
    case 7: 
      line1 = F("  Set Timeout"); 
      line2 = F("> Change PIN");
      break;
    case 8: 
      line1 = F("  Change PIN");
      display.setCursor(0, 12); display.print(line1);
      display.setCursor(0, 22); display.print(F("> ")); display.print(lockStatus);
      display.display();
      return; 
    case 9: 
      display.setCursor(0, 12); display.print(F("  ")); display.print(lockStatus);
      display.setCursor(0, 22); display.print(F("> Clear All Logs"));
      display.display();
      return; 
    case 10: 
      display.setCursor(0, 12); display.print(F("  Clear All Logs"));
      display.setCursor(0, 22); display.print(F("> Lock Screen"));
      display.display();
      return; 
    case 11: 
      display.setCursor(0, 12); display.print(F("  Lock Screen"));
      display.setCursor(0, 22); display.print(F("> ")); display.print(stealthStatus);
      display.display();
      return;
    case 12: 
      display.setCursor(0, 12); display.print(F("  ")); display.print(stealthStatus);
      display.setCursor(0, 22); display.print(F("> ")); display.print(modeStatus);
      display.display();
      return;
  }
  
  display.setCursor(0, 12); display.print(line1);
  display.setCursor(0, 22); display.print(line2);
  display.display();
}

void updateOutputs() {
  if (isScreenOff) return; 
  
  if (currentAlarmState != STATE_CRITICAL && currentAlarmState != STATE_MAX_THREAT) {
    noTone(buzzerPin);  
    isBeeping = false;  
  }

  const char* modeName = (currentMode == MODE_CASUAL) ? "Cas" : "Sen";

  switch (currentAlarmState) {
    case STATE_SAFE:
      digitalWrite(greenLedPin, HIGH); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, LOW);
      
      switch (currentUIState) {
        case UI_STATE_LOCKED: {
          display.clearDisplay();
          drawHeader();
          display.setTextColor(SSD1306_WHITE);
          display.setTextSize(1);
          display.setCursor(0, 12);
          display.print(F("SYSTEM ARMED"));
          display.setCursor(0, 22);
          display.print(F("Mode: ")); display.print(modeName);
          display.setCursor(74, 22); 
          display.print(F("C:")); display.print(totalCasualEvents);
          display.print(F(" S:")); display.print(totalSensitiveEvents);
          
          // Draw Icons
          if (isSystemLocked) {
            display.drawBitmap(118, 12, lock_bmp, 8, 8, SSD1306_WHITE);
          }
          // Draw Mute Icon if Stealth is ON (Small 'M' or similar)
          if (isStealthMode) {
             display.setCursor(110, 12);
             display.print(F("M"));
          }
          
          display.display(); 
          break;
        }
        case UI_STATE_MENU:
          drawMenu(); 
          break;

        case UI_STATE_LOG_CASUAL:
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          if (casualLogCount == 0) {
            updateOLED(F("CASUAL LOG"), F("No Logs Found"), false, true); 
          } else {
            display.setTextSize(1);
            display.setCursor(0, 12);
            display.print(F("CASUAL LOG ")); display.print(logViewIndex + 1);
            display.print(F(" of ")); display.print(casualLogCount);
            
            int actualIndex = (casualLogIndex - 1 - logViewIndex + 5) % 5;
            LogEntry entry = casualLog[actualIndex];
            
            display.setCursor(0, 22);
            printFormattedTime(entry.hour, entry.minute);
            display.print(F(" ")); printFormattedDate(clockDay, clockMonth);
            display.print(F(" ")); display.print(getThreatString(entry.alarmType));
            if (entry.reset) display.print(F(" @r"));
            else if (entry.disconnected) display.print(F(" @d"));
          }
          display.display();
          break;
          
        case UI_STATE_LOG_SENSITIVE:
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          if (sensitiveLogCount == 0) {
            updateOLED(F("SENSITIVE LOG"), F("No Logs Found"), false, true); 
          } else {
            display.setTextSize(1);
            display.setCursor(0, 12);
            display.print(F("SENSITIVE LOG ")); display.print(logViewIndex + 1);
            display.print(F(" of ")); display.print(sensitiveLogCount);
            
            int actualIndex = (sensitiveLogIndex - 1 - logViewIndex + 5) % 5;
            LogEntry entry = sensitiveLog[actualIndex];
            
            display.setCursor(0, 22);
            printFormattedTime(entry.hour, entry.minute);
            display.print(F(" ")); printFormattedDate(clockDay, clockMonth);
            display.print(F(" ")); display.print(getThreatString(entry.alarmType));
            if (entry.reset) display.print(F(" @r"));
            else if (entry.disconnected) display.print(F(" @d"));
          }
          display.display();
          break;

        case UI_STATE_LOG_MODE: 
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          if (modeLogCount == 0) {
            updateOLED(F("MODE LOG"), F("No Logs Found"), false, true); 
          } else {
            display.setTextSize(1);
            display.setCursor(0, 12);
            display.print(F("MODE LOG ")); display.print(logViewIndex + 1);
            display.print(F(" of ")); display.print(modeLogCount);
            
            int actualIndex = (modeLogIndex - 1 - logViewIndex + 5) % 5;
            ModeLogEntry entry = modeLog[actualIndex];
            
            const char* modeStr = (entry.fromCasual) ? "c > s" : "s > c";
            
            display.setCursor(0, 22);
            display.print(modeStr);
            display.print(F(" "));
            printFormattedTime(entry.hour, entry.minute);
            display.print(F(" ")); printFormattedDate(clockDay, clockMonth);
          }
          display.display();
          break;
          
        // --- PIN SCREENS ---
        case UI_STATE_PIN_ENTRY:
        case UI_STATE_PIN_ENTRY_OLD:
        case UI_STATE_PIN_ENTRY_NEW:
        case UI_STATE_PIN_ENTRY_CONFIRM: {
          display.clearDisplay(); 
          drawHeader(); 
          display.setTextColor(SSD1306_WHITE);
          display.setTextSize(1); // Force size 1
          
          if(currentUIState == UI_STATE_PIN_ENTRY) {
             display.setCursor(30, 12); display.print(F("Enter PIN:")); 
          } else if(currentUIState == UI_STATE_PIN_ENTRY_OLD) {
             display.setCursor(18, 12); display.print(F("Enter Old PIN:")); 
          } else if(currentUIState == UI_STATE_PIN_ENTRY_NEW) {
             display.setCursor(18, 12); display.print(F("Enter New PIN:")); 
          } else if(currentUIState == UI_STATE_PIN_ENTRY_CONFIRM) {
             display.setCursor(12, 12); display.print(F("Confirm New PIN:")); 
          }
          
          display.setCursor(44, 22); // Draw numbers on the bottom line
          
          for(int i=0; i<4; i++) {
            if (i == pinDigitIndex) {
              display.print(pinCurrentDigit); // Just the number
              display.print(F(" "));
            } else if (i < pinDigitIndex) {
              display.print(F("* ")); 
            } else {
              display.print(F("_ ")); 
            }
          }
          // Now, draw the underline manually
          int xPos = 44 + (pinDigitIndex * 12); // 12 pixels per char (6 wide + 6 space)
          display.drawFastHLine(xPos, 31, 6, SSD1306_WHITE); // x, y, width, color

          display.display();
          break;
        }

        case UI_STATE_WRONG_PIN:
        case UI_STATE_WRONG_PIN_MENU:
          updateOLED_WrongPin();
          break;
          
        case UI_STATE_PIN_SAVED:
          updateOLED(F(""), F("PIN SAVED"), true, true);
          break;
          
        case UI_STATE_NO_MATCH:
          updateOLED(F(""), F("NO MATCH"), true, true);
          break;
          
        case UI_STATE_SET_TIME: 
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          display.setTextSize(1); 
          display.setCursor(0, 12); 
          if (settingStep == 0) { 
            display.print(F("Set Hour: ["));
            if (settingValue < 10) display.print(F("0"));
            display.print(settingValue);
            display.print(F("]"));
          } else { 
            display.print(F("Set Minute: ["));
            if (settingValue < 10) display.print(F("0"));
            display.print(settingValue);
            display.print(F("]"));
          }
          display.display();
          break;
          
        case UI_STATE_SET_DATE: 
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          display.setTextSize(1); 
          display.setCursor(0, 12); 
          if (settingStep == 0) { 
            display.print(F("Set Day: ["));
            if (settingValue < 10) display.print(F("0"));
            display.print(settingValue);
            display.print(F("]"));
          } else { 
            display.print(F("Set Month: ["));
            if (settingValue < 10) display.print(F("0"));
            display.print(settingValue);
            display.print(F("]"));
          }
          display.display();
          break;
          
        case UI_STATE_SET_RANGE: 
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          display.setTextSize(1); 
          display.setCursor(0, 12); 
          display.print(F("Set Range (5-50cm):"));
          display.setCursor(0, 22);
          display.print(F("["));
          if (settingValue < 10) display.print(F("0"));
          display.print(settingValue);
          display.print(F("] cm"));
          display.display();
          break;
          
        case UI_STATE_SET_SLEEP: 
          display.clearDisplay(); drawHeader(); display.setTextColor(SSD1306_WHITE);
          display.setTextSize(1); 
          display.setCursor(0, 12); 
          display.print(F("Screen Timeout (10-25s):"));
          display.setCursor(0, 22);
          display.print(F("["));
          display.print(settingValue);
          display.print(F("] sec"));
          display.display();
          break;

        case UI_STATE_SPLASH:
          display.clearDisplay();
          // NO drawHeader() here
          display.drawBitmap(52, 4, doodle_bmp, 24, 24, SSD1306_WHITE); // Centered
          display.display();
          break;
      }
      break; 
      
    case STATE_SUSPICIOUS:
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, HIGH); digitalWrite(redLedPin, LOW);
      updateOLED(F("SUSPICIOUS"), F("Tamper/Prox/Vib"), true, true);
      break;
    
    case STATE_ROUND_CHECK:
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, HIGH);
      digitalWrite(redLedPin, LOW);
      updateOLED(F("SYSTEM CHECK"), F("Make a round!"), true, true);
      break;
      
    case STATE_PRIORITY_4:  
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, HIGH);   
      updateOLED(F("GUARD: LEVEL 4"), F("Prox / Vibration"), true, true);
      break;
    case STATE_PRIORITY_3:  
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, HIGH);   
      updateOLED(F("GUARD: LEVEL 3"), F("Touch Detected"), true, true);
      break;
    case STATE_PRIORITY_2:  
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, HIGH);   
      updateOLED(F("GUARD: LEVEL 2"), F("Prox + Vib"), true, true);
      break;
    case STATE_PRIORITY_1:
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, HIGH);   
      updateOLED(F("GUARD: LEVEL 1"), F("Touch + Prox"), true, true);
      break;
    case STATE_CRITICAL:  
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, HIGH);
      tone(buzzerPin, 1000);  
      updateOLED(F("ALARM: THEFT!"), F("CRITICAL!"), true, true);
      break;
    case STATE_MAX_THREAT:  
      digitalWrite(greenLedPin, LOW); digitalWrite(orangeLedPin, LOW); digitalWrite(redLedPin, HIGH);
      tone(buzzerPin, 2000);  
      updateOLED(F("MAX THREAT!"), F("ALL SENSORS!"), true, true);
      break;
  }
}

int readDistance() {
  long totalDuration = 0;
  for (int i = 0; i < 3; i++) {
    digitalWrite(trigPin, LOW); delayMicroseconds(2);
    digitalWrite(trigPin, HIGH); delayMicroseconds(10);
    digitalWrite(trigPin, LOW);
    totalDuration += pulseIn(echoPin, HIGH, 30000); 
    delay(5); 
  }
  
  long averageDuration = totalDuration / 3;
  if (averageDuration == 0) return 999; 
  return averageDuration * 0.0343 / 2;
}


void drawHeader() {
  if (isScreenOff) return;
  display.setTextSize(1); 
  display.fillRect(0, 0, SCREEN_WIDTH, 9, SSD1306_WHITE);
  display.setTextColor(SSD1306_BLACK); 
  display.setCursor(2, 1); 
  
  printFormattedTime(clockHour, clockMinute);
  
  display.setCursor(96, 1); 
  printFormattedDate(clockDay, clockMonth);
}
