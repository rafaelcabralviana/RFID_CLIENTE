/*
 * RFID RC522 - Arduino Uno
 * Código simples, rápido e preciso para leitura de tags RFID
 * 
 * Bibliotecas necessárias:
 * - MFRC522 by GithubCommunity
 * - SPI (incluída no Arduino IDE)
 * 
 * Conexões:
 * RC522    ->  Arduino Uno
 * SDA(SS)  ->  Pin 10
 * SCK      ->  Pin 13
 * MOSI     ->  Pin 11
 * MISO     ->  Pin 12
 * IRQ      ->  N/C (não conectado)
 * GND      ->  GND
 * RST      ->  Pin 9
 * 3.3V     ->  3.3V
 */

#include <SPI.h>
#include <MFRC522.h>

#define SS_PIN    10   // SDA (Chip Select)
#define RST_PIN   9    // RST (Reset)
#define BUZZER_PIN 2   // Buzzer
#define LED_PIN   3    // LED

MFRC522 mfrc522(SS_PIN, RST_PIN);

// Variáveis para controle de leituras
String lastUID = "";
unsigned long lastReadTime = 0;
const unsigned long READ_INTERVAL = 100; // 100ms entre leituras (permite leituras contínuas enquanto cartão está presente)
bool cardPresent = false;

void setup() {
  Serial.begin(9600);
  SPI.begin();
  mfrc522.PCD_Init();
  
  // Configura buzzer como saída
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  
  // Configura LED como saída
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  
  // Aguarda inicialização do módulo
  delay(100);
  
  // Mensagem inicial
  Serial.println("RFID RC522 Ready");
  Serial.flush();
}

void loop() {
  unsigned long currentTime = millis();
  
  // Verifica se há cartão presente
  if (mfrc522.PICC_IsNewCardPresent() && mfrc522.PICC_ReadCardSerial()) {
    // Cartão detectado - lê UID
    String uid = "";
    for (byte i = 0; i < mfrc522.uid.size; i++) {
      if (mfrc522.uid.uidByte[i] < 0x10) {
        uid += "0"; // Adiciona zero à esquerda se necessário
      }
      uid += String(mfrc522.uid.uidByte[i], HEX);
      uid.toUpperCase();
    }
    
    // Remove zeros extras e normaliza
    uid.trim();
    uid.toUpperCase();
    
    // VALIDAÇÃO: UID deve ter 8, 14 ou 20 caracteres hex (4, 7 ou 10 bytes)
    int uidLength = uid.length();
    if (uidLength != 8 && uidLength != 14 && uidLength != 20) {
      // UID inválido - não envia
      mfrc522.PICC_HaltA();
      mfrc522.PCD_StopCrypto1();
      return;
    }
    
    // Detecta se é cartão novo (diferente do anterior) OU se passou intervalo mínimo
    bool isNewCard = (uid != lastUID);
    bool intervalPassed = (currentTime - lastReadTime >= READ_INTERVAL);
    
    // ENVIA leitura se:
    // 1. É cartão diferente (novo cartão colocado) OU
    // 2. É mesmo cartão mas passou intervalo (leituras contínuas enquanto presente)
    if (isNewCard || intervalPassed) {
      // BEEP: toca buzzer quando detecta leitura (100ms)
      tone(BUZZER_PIN, 1000, 100); // Frequência 1000Hz por 100ms
      
      // LED: acende quando detecta leitura
      digitalWrite(LED_PIN, HIGH);
      
      // Lê SAK se disponível
      byte sak = mfrc522.uid.sak;
      String sakStr = "";
      if (sak < 0x10) {
        sakStr += "0";
      }
      sakStr += String(sak, HEX);
      sakStr.toUpperCase();
      
      // Formato de saída: "Card UID: XX XX XX XX"
      Serial.print("Card UID: ");
      
      // Formata UID com espaços a cada 2 caracteres
      for (int i = 0; i < uidLength; i += 2) {
        if (i > 0) Serial.print(" ");
        Serial.print(uid.substring(i, min(i + 2, uidLength)));
      }
      
      Serial.println(); // Quebra de linha
      
      // Envia SAK também
      if (sakStr.length() > 0) {
        Serial.print("Card SAK: ");
        Serial.println(sakStr);
      }
      
      Serial.flush(); // Garante que dados foram enviados
      
      // Apaga LED após 100ms (feedback visual breve)
      delay(100);
      digitalWrite(LED_PIN, LOW);
      
      // Atualiza variáveis de controle
      lastUID = uid;
      lastReadTime = currentTime;
      cardPresent = true; // Marca que há cartão presente
    }
    
    // Halt e para comunicação (importante para liberar o módulo)
    mfrc522.PICC_HaltA();
    mfrc522.PCD_StopCrypto1();
  } else {
    // Nenhum cartão detectado
    if (cardPresent) {
      // Cartão foi removido - reset para permitir nova leitura quando colocado novamente
      cardPresent = false;
      lastUID = ""; // Reset UID para permitir leitura do mesmo cartão quando recolocado
      noTone(BUZZER_PIN); // Garante que buzzer está desligado
      digitalWrite(LED_PIN, LOW); // Garante que LED está apagado
    }
  }
}
