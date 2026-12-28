// Petit écran générique Pepit : ESP32 + écran couleur, en wifi.
//
// Pepit dessine l'instrument et envoie l'image ; la carte ne fait que l'afficher. Elle ne
// sait pas ce qu'elle montre : changer de cadran, c'est changer le profil dans Pepit, sans
// reprogrammer la carte.
//
// Le programme est le même pour tous : le wifi, le nom de la carte et son port sont donnés
// par Pepit au câble USB (page Périphériques, « Programmer en carte Pepit… ») et gardés dans
// la mémoire de la carte. L'adresse du PC est facultative : la carte cherche Pepit sur le
// réseau. Un autre modèle d'écran : un pilote de plus (voir ecran_st7687s.h) et un
// environnement dans platformio.ini.
//
// Au câble USB (115200 bauds, lignes de texte ; textes libres en hexadécimal UTF-8) :
//   « ? »  → la carte se présente : la ligne ci-dessous, puis programme=, wifi=, ip=…
//   « R ssid=… cle=… nom=… port=8094 hote=… » → elle garde ces réglages, répond « REGLE » et
//   redémarre. Sans « cle= », le mot de passe déjà gardé reste. Il n'est jamais relu.
//
// Pour trouver Pepit : la carte diffuse « PEPIT-ECRAN? 8094 » (UDP, sur son port) ; Pepit
// répond « PEPIT-ECRAN! 8094 », et la carte se connecte à l'adresse qui a répondu.
//
// Protocole (décrit aussi dans pepit/hw/ecran_reseau.py) : la carte se connecte à Pepit et
// se présente d'une ligne,
//   PEPIT-ECRAN version=1 ecran=st7687s largeur=128 hauteur=128 rond=1
// puis reçoit des messages, en-tête de 17 octets petit-boutiste et données :
//   « PEPI », type (1), x, y, largeur, hauteur (2 chacun), taille des données (4)
//   type 1 : une zone, en RGB565 petit-boutiste, ligne par ligne
//   type 2 : fin de l'image (x : son numéro) ; la carte l'affiche et répond « OK <numéro> »
// Pepit envoie au moins une fin d'image toutes les 2 s : silence = liaison perdue.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#include <Preferences.h>

#if defined(ECRAN_ST7687S)
#include "ecran_st7687s.h"
#else
#error "aucun ecran choisi : voir build_flags dans platformio.ini"
#endif
#include "police.h"

const char VERSION[] = "1";            // du programme (Pepit propose de le mettre à jour)

const uint32_t SILENCE = 10000;         // ms sans rien recevoir : on se reconnecte
const uint32_t ATTENTE_ZONE = 3000;     // ms au plus pour recevoir un message commencé
const uint32_t REPRISE = 2000;          // ms entre deux essais de connexion
const uint32_t ESSAI_WIFI = 20000;      // ms avant de recommencer la connexion au wifi

const uint8_t ZONE = 1, FIN = 2;
struct __attribute__((packed)) Entete {
  char magie[4];
  uint8_t type;
  uint16_t x, y, l, h;
  uint32_t taille;
};
static_assert(sizeof(Entete) == 17, "en-tete de 17 octets");

uint16_t fb[W * H];                     // l'image, RGB565
bool changee[H];                        // lignes à renvoyer à l'écran
WiFiClient client;
WiFiUDP udp;                            // recherche de Pepit
uint32_t dernier = 0;                   // instant du dernier message reçu

// Messages ************************************************************************
void texte(const char* s, int y, int zoom) {
  int x0 = (W - ((int)strlen(s) * 6 - 1) * zoom) / 2;
  for (; *s; s++, x0 += 6 * zoom) {
    const uint8_t* g = glyphe(toupper(*s));   // la police n'a que des majuscules
    for (int j = 0; j < 7 * zoom; j++)
      for (int i = 0; i < 5 * zoom; i++) {
        int x = x0 + i, yy = y + j;
        if (((g[j / zoom] >> (4 - i / zoom)) & 1) && x >= 0 && x < W && yy >= 0 && yy < H)
          fb[yy * W + x] = 0xAD55;      // gris clair
      }
  }
}

void message(const char* titre, const char* detail1 = "", const char* detail2 = "") {
  memset(fb, 0, sizeof(fb));
  texte(titre, H / 2 - 18, 2);
  texte(detail1, H / 2 + 8, 1);
  texte(detail2, H / 2 + 22, 1);
  envoyerLignes(fb, 0, H - 1);
}

// Réglages, gardés dans la mémoire de la carte ************************************
struct Reglages {
  String ssid, cle, nom, hote;          // hote vide : chercher Pepit sur le réseau
  uint16_t port;
};
Reglages reg;
enum { RESEAU_SANS, RESEAU_ESSAI, RESEAU_ABSENT, RESEAU_REFUSE, RESEAU_OK };
const char* const NOMS_WIFI[] = {"sans", "essai", "absent", "refuse", "ok"};
volatile int refus = RESEAU_ESSAI;          // pourquoi le wifi ne vient pas
bool enLigne = false;                   // wifi connecté, vu par loop()

void lireReglages() {
  Preferences p;
  p.begin("pepit", false);              // créé la première fois
  reg.ssid = p.getString("ssid", "");
  reg.cle = p.getString("cle", "");
  reg.nom = p.getString("nom", "pepit-ecran");
  reg.hote = p.getString("hote", "");
  reg.port = p.getUShort("port", 8094);
  p.end();
}

int etatWifi() {
  if (!reg.ssid.length()) return RESEAU_SANS;
  return WiFi.status() == WL_CONNECTED ? RESEAU_OK : refus;
}

String enHexa(const String& s) {
  String r;
  char deux[3];
  for (size_t i = 0; i < s.length(); i++) {
    snprintf(deux, sizeof(deux), "%02x", (uint8_t)s[i]);
    r += deux;
  }
  return r;
}

String deHexa(const String& h) {
  String r;
  for (size_t i = 0; i + 1 < h.length(); i += 2)
    r += (char)strtol(h.substring(i, i + 2).c_str(), nullptr, 16);
  return r;
}

void presenter(Print& ou) {             // début commun au câble USB et au réseau
  ou.printf("PEPIT-ECRAN version=1 ecran=%s largeur=%d hauteur=%d rond=%d", ECRAN_NOM, W, H,
            ECRAN_ROND);
}

void presenterSerie() {                 // le mot de passe n'y est jamais
  presenter(Serial);
  Serial.printf(" programme=%s wifi=%s ip=%s pepit=%d port=%u nom=%s ssid=%s hote=%s\n", VERSION,
                NOMS_WIFI[etatWifi()], WiFi.localIP().toString().c_str(),
                client.connected() ? 1 : 0, reg.port, enHexa(reg.nom).c_str(),
                enHexa(reg.ssid).c_str(), enHexa(reg.hote).c_str());
}

// Champ « nom=valeur » d'une ligne ; faux s'il n'y est pas
bool champ(const String& l, const char* nom, String& valeur) {
  String cherche = String(" ") + nom + "=";
  int i = l.indexOf(cherche);
  if (i < 0) return false;
  i += cherche.length();
  int fin = l.indexOf(' ', i);
  valeur = l.substring(i, fin < 0 ? l.length() : fin);
  return true;
}

void regler(const String& l) {
  String v, port;
  if (!champ(l, "ssid", v) || !v.length() || !champ(l, "port", port) || port.toInt() < 1024 ||
      port.toInt() > 65535) {
    Serial.println("ERREUR");
    return;
  }
  Preferences p;
  p.begin("pepit", false);
  p.putString("ssid", deHexa(v));
  if (champ(l, "cle", v)) p.putString("cle", deHexa(v));
  if (champ(l, "nom", v) && v.length()) p.putString("nom", deHexa(v));
  if (champ(l, "hote", v)) p.putString("hote", deHexa(v));
  p.putUShort("port", port.toInt());
  p.end();
  Serial.println("REGLE");
  Serial.flush();
  client.stop();
  delay(100);
  ESP.restart();
}

void lireSerie() {
  static String ligne;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      ligne.trim();
      if (ligne == "?") presenterSerie();
      else if (ligne.startsWith("R ")) regler(ligne);
      ligne = "";
    } else if (ligne.length() < 700) {
      ligne += c;
    }
  }
}

void messageAttente() {                 // l'adresse de la carte sert à la reprogrammer
  char pc[48];
  if (reg.hote.length()) snprintf(pc, sizeof(pc), "%s:%u", reg.hote.c_str(), reg.port);
  else snprintf(pc, sizeof(pc), "PEPIT PORT %u", reg.port);
  message("ATTENTE", pc, WiFi.localIP().toString().c_str());
}

void messageWifi() {
  int w = etatWifi();
  if (w == RESEAU_SANS) message("SANS WIFI", "REGLER DANS PEPIT", "AU CABLE USB");
  else message("WIFI", w == RESEAU_ABSENT ? "RESEAU INTROUVABLE" : w == RESEAU_REFUSE ? "MOT DE PASSE" :
               reg.nom.c_str(), w == RESEAU_REFUSE ? "REFUSE" : "");
}

// Réception ***********************************************************************
bool lire(void* ou, size_t n) {         // exactement n octets, ou faux
  uint8_t* p = (uint8_t*)ou;
  uint32_t t0 = millis();
  while (n) {
    int k = client.read(p, n);
    if (k > 0) {
      p += k;
      n -= k;
    } else {
      if (!client.connected() || millis() - t0 > ATTENTE_ZONE) return false;
      delay(1);
    }
  }
  return true;
}

void afficher() {                       // seulement les lignes changées, par groupes
  for (int y = 0; y < H; y++) {
    if (!changee[y]) continue;
    int y0 = y;
    while (y < H && changee[y]) changee[y++] = false;
    envoyerLignes(fb, y0, y - 1);
  }
}

// Un message de Pepit ; faux s'il est incompréhensible (on coupe et on recommence)
bool recevoir() {
  Entete e;
  if (!lire(&e, sizeof(e)) || memcmp(e.magie, "PEPI", 4)) return false;
  if (e.type == FIN) {
    if (e.taille) return false;
    afficher();
    client.printf("OK %u\n", e.x);
    return true;
  }
  if (e.type != ZONE || !e.l || !e.h || e.x + e.l > W || e.y + e.h > H ||
      e.taille != 2UL * e.l * e.h)
    return false;
  for (int y = e.y; y < e.y + e.h; y++) {
    if (!lire(fb + y * W + e.x, 2 * e.l)) return false;
    changee[y] = true;
  }
  return true;
}

void couper() {
  client.stop();
  memset(changee, 0, sizeof(changee));
  if (WiFi.status() == WL_CONNECTED) messageAttente();
}

// Recherche de Pepit **************************************************************
void demander() {                       // à tout le réseau local
  udp.beginPacket(WiFi.broadcastIP(), reg.port);
  udp.printf("PEPIT-ECRAN? %u", reg.port);
  udp.endPacket();
}

bool reponse(IPAddress& pc) {
  char attendu[32], recu[32];
  snprintf(attendu, sizeof(attendu), "PEPIT-ECRAN! %u", reg.port);
  while (udp.parsePacket() > 0) {
    int n = udp.read(recu, sizeof(recu) - 1);
    recu[n > 0 ? n : 0] = 0;
    if (!strcmp(recu, attendu)) {
      pc = udp.remoteIP();
      return true;
    }
  }
  return false;
}

bool joindrePepit() {                   // un essai toutes les REPRISE ms
  static uint32_t essai = 0;
  IPAddress pc;
  bool trouve = !reg.hote.length() && reponse(pc);
  if (!trouve) {
    if (essai && millis() - essai < REPRISE) return false;
    essai = millis();
    if (!reg.hote.length()) {
      demander();
      return false;
    }
  }
  bool ok = trouve ? client.connect(pc, reg.port, 1000)
                   : client.connect(reg.hote.c_str(), reg.port, 1000);
  essai = millis();
  if (!ok) return false;
  client.setNoDelay(true);
  presenter(client);
  client.print("\n");
  return true;
}

// Programme ***********************************************************************
void setup() {
  Serial.setRxBufferSize(1024);         // une ligne de réglages entière
  Serial.begin(115200);
  lireReglages();
  ecranInit();
  presenterSerie();
  messageWifi();
  if (!reg.ssid.length()) return;
  WiFi.persistent(false);               // les réglages sont gardés ici, pas en double
  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t info) {
    int r = info.wifi_sta_disconnected.reason;
    if (r == WIFI_REASON_NO_AP_FOUND) refus = RESEAU_ABSENT;
    else if (r == WIFI_REASON_AUTH_FAIL || r == WIFI_REASON_4WAY_HANDSHAKE_TIMEOUT ||
             r == WIFI_REASON_HANDSHAKE_TIMEOUT)
      refus = RESEAU_REFUSE;
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(reg.nom.c_str());
  WiFi.setSleep(false);                 // images sans à-coups
  WiFi.begin(reg.ssid.c_str(), reg.cle.c_str());
}

void wifiVenu() {
  static bool ota = false;
  refus = RESEAU_ESSAI;
  udp.begin(reg.port);
  if (!ota) {                           // mise à jour en wifi
    ota = true;
    ArduinoOTA.setHostname(reg.nom.c_str());
    ArduinoOTA.onStart([]() {
      client.stop();
      message("MAJ", reg.nom.c_str());
    });
    ArduinoOTA.begin();
  }
  messageAttente();
}

void loop() {
  static uint32_t essaiWifi = millis();
  static int montre = RESEAU_ESSAI;         // état affiché
  static bool relie = false;
  lireSerie();
  if (!reg.ssid.length()) {
    delay(20);
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    if (enLigne) {
      enLigne = relie = false;
      client.stop();
      udp.stop();
      essaiWifi = millis();
      montre = RESEAU_OK;
    }
    if (montre != refus) {
      montre = refus;
      messageWifi();
    }
    if (millis() - essaiWifi > ESSAI_WIFI) {
      essaiWifi = millis();
      WiFi.disconnect();
      WiFi.begin(reg.ssid.c_str(), reg.cle.c_str());
    }
    delay(20);
    return;
  }
  if (!enLigne) {
    enLigne = true;
    wifiVenu();
  }
  ArduinoOTA.handle();

  if (!client.connected()) {
    if (relie) {                        // Pepit arrêté : pas d'image figée trompeuse
      relie = false;
      couper();
    }
    relie = joindrePepit();
    dernier = millis();
    if (!relie) delay(10);
    return;
  }
  if (client.available()) {
    if (recevoir()) {
      dernier = millis();
    } else {
      relie = false;
      couper();
    }
  } else if (millis() - dernier > SILENCE) {
    relie = false;
    couper();
  } else {
    delay(1);
  }
}
