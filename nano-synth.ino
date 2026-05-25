void setup() {
  Serial.begin(115200);
  pinMode(2, INPUT_PULLUP); // Start/Stop
}

void loop() {
  // Read all pins
  int s1   = analogRead(A0);
  int s2   = analogRead(A1);
  int s3   = analogRead(A2);
  int s4   = analogRead(A3);
  int bpm  = analogRead(A4);
  int wave = analogRead(A5);
  int btn  = digitalRead(2);
  
  // Send all data in one line
  Serial.print(s1);   Serial.print(",");
  Serial.print(s2);   Serial.print(",");
  Serial.print(s3);   Serial.print(",");
  Serial.print(s4);   Serial.print(",");
  Serial.print(bpm);  Serial.print(",");
  Serial.print(wave); Serial.print(",");
  Serial.println(btn);
  
  // 20ms delay
  delay(20); 
}