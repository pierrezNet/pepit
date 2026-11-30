// Compas magnétique de secours du BAe 146 : ESP32 + écran rond DFRobot 2,2" (DFR0529,
// contrôleur ST7687S, 128 x 128), en wifi.
//
// Le compas est dessiné comme le vrai, à bain d'huile : un tambour gradué qui tourne
// derrière une fenêtre, avec un repère vertical. On lit le tambour par l'arrière : cap
// au nord, le E est à GAUCHE du repère et le W à droite (comme sur l'avion).
//
// La carte se connecte au PC qui fait tourner Pepit (serveur IOCP, port 8092) et demande
// la variable 230 : le cap lu au compas, en dixièmes de degré (0 à 3599), envoyé par
// Pepit (config/avions/bae146-jf/compas.yaml). Entre deux valeurs (20 par seconde), la
// carte fait glisser le tambour pour qu'il tourne sans à-coups.
//
// Mise à jour possible en wifi (OTA, nom pepit-compas, adresse 192.168.1.52).
// Avant de compiler : copier secrets.h.example en secrets.h et y mettre le wifi.
//
// Pilote de l'écran écrit pour ce programme ; séquence d'initialisation du ST7687S reprise
// de la bibliothèque DFRobot_ST7687S (licence MIT, https://github.com/DFRobot/DFRobot_ST7687S).

#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#include <math.h>
#include "soc/gpio_struct.h"
#include "secrets.h"            // WIFI_SSID, WIFI_PASSWORD (jamais publié)
#include "etiquettes.h"         // chiffres lissés du tambour (fabriqués par etiquettes.py)

struct Rvb { float r, g, b; };         // couleur en flottants (déclarée avant toute fonction)

// -------------------- VERSION 1.0.0 (BAe 146, Pepit) ----------------------

// Câblage *************************************************************************
// écran DFR0529 → ESP32 : VCC → 5 V, GND → GND, SPI_MOSI → 23, SPI_SCL → 18,
// WR → 16, CS → 5, RS → 4, LCK → 17
const int PIN_MOSI = 23, PIN_SCK = 18, PIN_WR = 16, PIN_CS = 5, PIN_RS = 4, PIN_LCK = 17;
const uint32_t SPI_HZ = 16000000;      // horloge du registre à décalage 74HC595 de l'écran
                                       // (image brouillée : revenir à 8000000)
// Sens de l'image (registre MADCTL du ST7687S). 0x40 : tourné de 180° par rapport à la
// bibliothèque DFRobot (0x80), pour l'écran monté connecteur vers la gauche.
// Image retournée ou en miroir : essayer 0x00, 0x80 ou 0xC0.
const uint8_t ORIENTATION = 0x40;

// Réseau **************************************************************************
const char* HOST = "pepit-compas";     // nom de la carte sur le réseau et pour l'OTA
IPAddress ip(192, 168, 1, 52);         // adresse fixe (carburant : .50, vitesses : .51)
IPAddress gateway(192, 168, 1, 1);
IPAddress subnet(255, 255, 255, 0);
IPAddress dns1(1, 1, 1, 1);
IPAddress dns2(8, 8, 8, 8);
IPAddress serveriocp(192, 168, 1, 20); // PC qui fait tourner Pepit
const uint16_t PORT_IOCP = 8092;
const int VAR_CAP = 230;               // cap du compas, en dixièmes de degré
const int VAR_ROULIS = 231;            // inclinaison de l'avion, dixièmes de degré (aile droite basse > 0)
const int VAR_TANGAGE = 232;           // assiette de l'avion, dixièmes de degré (nez haut > 0)
const int VAR_LAMPE = 233;             // éclairage du compas, 0 à 100 %
const int VAR_JOUR = 234;              // lumière du jour dehors, 0 à 100 %
const float PLEIN_JOUR = 50.0f;        // % : au-delà, plein jour (X-Plane donne ~78 % à midi)

WiFiClient client;
String ligne = "";

// Couleurs (RGB565) ***************************************************************
constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3);
}
// Couleurs du compas, de jour et sous sa lampe (mélangées selon la lumière, voir
// preparerEclairage) : rouge, vert, bleu de 0 à 255
const Rvb BOULE_JOUR = {26, 26, 28};          // boule noire au centre (plus sombre au bord)
const Rvb BOULE_LAMPE = {34, 20, 8};          // lueur chaude dans la boule, lampe allumée
const Rvb GRAVURE_JOUR = {235, 235, 225};     // graduations et chiffres, de jour
const Rvb GRAVURE_LAMPE = {255, 185, 105};    // sous la lampe : ambre-blanc
const Rvb REPERE_JOUR = {255, 140, 0};        // repère vertical (lubber line)
const float NUIT = 0.05f;                     // ce qu'on devine encore, nuit noire sans lampe
const uint16_t TEXTE = rgb(170, 170, 170);    // messages d'état

// Écran : pilote ST7687S derrière un registre à décalage 74HC595 ******************
// Chaque octet part en SPI vers le 74HC595 ; LCK le présente au ST7687S, WR l'y écrit ;
// RS choisit commande (0) ou donnée (1).
const int W = 128, H = 128;
SPIClass spi(VSPI);
spi_t* bus = nullptr;                   // le circuit SPI lui-même : écriture sans détour
uint16_t fb[W * H];                     // image en mémoire, envoyée par morceaux

static inline void haut(int pin) { GPIO.out_w1ts = (1UL << pin); }
static inline void bas(int pin) { GPIO.out_w1tc = (1UL << pin); }

static inline void octet(uint8_t b) {
  spiWriteByteNL(bus, b);                // attend la fin de l'envoi
  haut(PIN_LCK); haut(PIN_LCK);          // écritures doublées : impulsions assez longues
  bas(PIN_LCK);
  bas(PIN_WR); bas(PIN_WR);
  haut(PIN_WR);
}

void commande(uint8_t c) { bas(PIN_RS); bas(PIN_CS); octet(c); haut(PIN_CS); }
void donnee(uint8_t d) { haut(PIN_RS); bas(PIN_CS); octet(d); haut(PIN_CS); }

void commandeDonnees(uint8_t c, const uint8_t* d, int n) {
  commande(c);
  for (int i = 0; i < n; i++) donnee(d[i]);
}

void ecranInit() {
  for (int pin : {PIN_CS, PIN_RS, PIN_WR, PIN_LCK}) pinMode(pin, OUTPUT);
  haut(PIN_CS); haut(PIN_RS); haut(PIN_WR); bas(PIN_LCK);
  spi.begin(PIN_SCK, -1, PIN_MOSI, -1);
  spi.beginTransaction(SPISettings(SPI_HZ, MSBFIRST, SPI_MODE0));   // seul sur le bus
  bus = spi.bus();
  delay(120);
  // séquence de la bibliothèque DFRobot_ST7687S (begin), dans le même ordre
  commande(0xD7); donnee(0x9F);
  commande(0xE0); donnee(0x00); delay(10);
  commande(0xFA); donnee(0x01); delay(20);
  commande(0xE3); delay(20);
  commande(0xE1);
  commande(0x28);
  commande(0x11); delay(30);
  { const uint8_t d[] = {0x17, 0x01}; commandeDonnees(0xC0, d, 2); }
  commande(0x25); donnee(0x1E);
  commande(0xC3); donnee(0x03);
  commande(0xC4); donnee(0x07);
  commande(0xC5); donnee(0x01);
  commande(0xCB); donnee(0x01);
  commande(0xB7); donnee(0x00);
  commande(0xD0); donnee(0x1D);
  commande(0xB5); donnee(0x89);
  commande(0xBD); donnee(0x02);
  { const uint8_t d[] = {0x07, 0x0C, 0x0C, 0x12}; commandeDonnees(0xF0, d, 4); }
  { const uint8_t d[] = {0x33, 0x33, 0x33, 0x00, 0x33, 0x66, 0x66, 0x66};
    commandeDonnees(0xF4, d, 8); }
  commande(0x20);
  { const uint8_t d[] = {0x00, 0x7F}; commandeDonnees(0x2A, d, 2); commandeDonnees(0x2B, d, 2); }
  commande(0x3A); donnee(0x05);          // 16 bits par pixel (RGB565)
  commande(0x36); donnee(ORIENTATION);
  commande(0xB0); donnee(0x7F);
  commande(0x29);
  { const uint8_t d[] = {0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E,
                         0x10, 0x12, 0x14, 0x16, 0x18, 0x1A, 0x1C, 0x1E};
    commandeDonnees(0xF9, d, 16); }
  commande(0x29);
}

// Envoie les lignes y0 à y1 de l'image en mémoire
void envoyerLignes(int y0, int y1) {
  const uint8_t cx[] = {0, W - 1};
  const uint8_t cy[] = {(uint8_t)y0, (uint8_t)y1};
  commandeDonnees(0x2A, cx, 2);
  commandeDonnees(0x2B, cy, 2);
  commande(0x2C);
  haut(PIN_RS); bas(PIN_CS);
  for (int i = y0 * W; i < (y1 + 1) * W; i++) {
    octet(fb[i] >> 8);
    octet(fb[i] & 0xFF);
  }
  haut(PIN_CS);
}

// Dessin en mémoire ***************************************************************
static inline void point(int x, int y, uint16_t c) {
  if (x >= 0 && x < W && y >= 0 && y < H) fb[y * W + x] = c;
}

void rectangle(int x0, int y0, int w, int h, uint16_t c) {
  for (int y = y0; y < y0 + h; y++)
    for (int x = x0; x < x0 + w; x++) point(x, y, c);
}

// Couleur atténuée : f = 1 (pleine) à 0 (noir)
uint16_t ombre(uint16_t c, float f) {
  if (f < 0) f = 0;
  if (f > 1) f = 1;
  int r = ((c >> 11) & 0x1F) * f, g = ((c >> 5) & 0x3F) * f, b = (c & 0x1F) * f;
  return (r << 11) | (g << 5) | b;
}

// Mélange de c sur la couleur déjà en place, opacité a de 0 à 1
static inline void melanger(int x, int y, uint16_t c, float a) {
  if (x < 0 || x >= W || y < 0 || y >= H || a <= 0.004f) return;
  uint16_t& f = fb[y * W + x];
  if (a >= 0.996f) { f = c; return; }
  int r = ((f >> 11) & 0x1F) + (((c >> 11) & 0x1F) - ((f >> 11) & 0x1F)) * a;
  int g = ((f >> 5) & 0x3F) + (((c >> 5) & 0x3F) - ((f >> 5) & 0x3F)) * a;
  int b = (f & 0x1F) + ((c & 0x1F) - (f & 0x1F)) * a;
  f = (r << 11) | (g << 5) | b;
}

const Etiquette* etiquette(const char* t) {
  for (int i = 0; i < NB_ETIQUETTES; i++)
    if (!strcmp(ETIQUETTES[i].texte, t)) return &ETIQUETTES[i];
  return nullptr;
}

// Étiquette lissée centrée sur cx (fractionnaire), haut en y, tassée en largeur par sx
// (1 = largeur réelle) : chaque colonne de l'écran prend la moyenne des colonnes de
// l'étiquette qu'elle recouvre. Dessinée entre ymin et ymax.
void poser(const Etiquette* e, float cx, int y, float sx, uint16_t c, int ymin = 0, int ymax = H - 1) {
  if (!e || sx <= 0.05f) return;
  float larg = e->largeur * sx, xl = cx - larg / 2;
  for (int X = (int)floorf(xl); X <= (int)floorf(xl + larg); X++) {
    float s0 = (fmaxf(X, xl) - xl) / sx, s1 = (fminf(X + 1, xl + larg) - xl) / sx;
    if (s1 <= s0) continue;
    for (int r = 0; r < e->hauteur; r++) {
      int yy = y + r;
      if (yy < ymin || yy > ymax) continue;
      const uint8_t* ligne = e->opacite + r * e->largeur;
      float somme = 0;
      for (int k = (int)s0; k < e->largeur && k < s1; k++)
        somme += (fminf(k + 1, s1) - fmaxf(k, s0)) * ligne[k];
      melanger(X, yy, c, somme * sx / 255.0f);
    }
  }
}

// Police 5 x 7 (petits messages) : une ligne de 5 points par octet (bit 4 = colonne de gauche)
const char CARACTERES[] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.: ";
const uint8_t POLICE[][7] = {
  {0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E},  // 0
  {0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E},  // 1
  {0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F},  // 2
  {0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E},  // 3
  {0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02},  // 4
  {0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E},  // 5
  {0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E},  // 6
  {0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08},  // 7
  {0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E},  // 8
  {0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C},  // 9
  {0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11},  // A
  {0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E},  // B
  {0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E},  // C
  {0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C},  // D
  {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F},  // E
  {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10},  // F
  {0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F},  // G
  {0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11},  // H
  {0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E},  // I
  {0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C},  // J
  {0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11},  // K
  {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F},  // L
  {0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11},  // M
  {0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11},  // N
  {0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E},  // O
  {0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10},  // P
  {0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D},  // Q
  {0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11},  // R
  {0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E},  // S
  {0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04},  // T
  {0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E},  // U
  {0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04},  // V
  {0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A},  // W
  {0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11},  // X
  {0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04},  // Y
  {0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F},  // Z
  {0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00},  // -
  {0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C},  // .
  {0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00},  // :
  {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00},  // espace
};

const uint8_t* glyphe(char c) {
  const char* p = c ? strchr(CARACTERES, c) : nullptr;
  return POLICE[p ? p - CARACTERES : sizeof(CARACTERES) - 2];
}

// Texte centré sur cx, haut en y. sx : largeur d'un point (fractionnaire : chiffres
// tassés sur les côtés du tambour) ; sy : hauteur d'un point. Dessiné entre ymin et ymax.
void texte(const char* s, float cx, int y, float sx, int sy, uint16_t c, int ymin = 0, int ymax = H - 1) {
  int n = strlen(s);
  if (n == 0 || sx <= 0.05f) return;
  int colonnes = n * 6 - 1;                      // 5 points + 1 d'espace par caractère
  float largeur = colonnes * sx;
  int x0 = (int)lroundf(cx - largeur / 2);
  for (int u = 0; u < (int)ceilf(largeur); u++) {
    int src = (int)(u / sx);
    if (src >= colonnes || src % 6 == 5) continue;
    const uint8_t* g = glyphe(s[src / 6]);
    int col = src % 6;
    for (int row = 0; row < 7; row++) {
      if (!((g[row] >> (4 - col)) & 1)) continue;
      for (int k = 0; k < sy; k++) {
        int yy = y + row * sy + k;
        if (yy >= ymin && yy <= ymax) point(x0 + u, yy, c);
      }
    }
  }
}

// Compas **************************************************************************
const int CX = 64, CY = 64;            // centre de l'écran ; axe du repère
const int FENETRE_Y = 37, FENETRE_H = 54;   // bande des graduations, avion à plat
const float RAYON = 80.0f;             // rayon apparent du tambour, en pixels
const float BUTEE = 18.0f;             // la rose bute à 18° d'inclinaison ou d'assiette
const float EFFET = 0.5f;              // part de l'inclinaison et de l'assiette montrée par la
                                       // rose (1 = tout ; 0,5 : effets réduits de moitié)
const float AMORTI = 0.3f;             // s : retard de la rose qui penche (le liquide amortit)

float ecart(float a) {                 // ramené entre -180 et 180
  a = fmodf(a + 180.0f, 360.0f);
  if (a < 0) a += 360.0f;
  return a - 180.0f;
}

// Fond : une boule noire sur tout l'écran rond, à peine plus claire au centre (volume).
// Le volume est calculé une fois au démarrage ; les couleurs, à chaque changement de
// lumière (jour, lampe du compas).
uint16_t* fondTab = nullptr;           // W x H, couleur du fond (réservé au démarrage)
uint8_t* volume = nullptr;             // W x H, éclairage de la boule (0 à 255)
// couleur des graduations selon leur distance à l'axe (cylindre : plus sombre au bord)
const int ECLAIRAGE_W = 2 * (W + 2 * 24);
uint16_t eclairage[ECLAIRAGE_W];
uint16_t couleurRepere = rgb(255, 140, 0);
float jour = 1.0f, lampe = 0.0f;       // lumière du jour, lampe du compas (0 à 1), en fondu

uint16_t vers565(Rvb c) {
  return rgb((uint8_t)constrain(c.r, 0, 255), (uint8_t)constrain(c.g, 0, 255),
             (uint8_t)constrain(c.b, 0, 255));
}

// Mélange jour + lampe : de jour la rose est blanche ; de nuit sans lampe on la devine à
// peine ; lampe allumée, les graduations prennent une lueur ambre selon le rhéostat
Rvb lumiere(Rvb diurne, Rvb sousLampe) {
  float j = NUIT + (1 - NUIT) * jour;
  return {diurne.r * j + sousLampe.r * lampe, diurne.g * j + sousLampe.g * lampe,
          diurne.b * j + sousLampe.b * lampe};
}

void preparerEclairage() {
  Rvb g = lumiere(GRAVURE_JOUR, GRAVURE_LAMPE);
  for (int i = 0; i < ECLAIRAGE_W; i++) {
    float t = (i - ECLAIRAGE_W / 2) / RAYON;
    float f = 0.25f + 0.75f * (fabsf(t) < 1 ? sqrtf(1 - t * t) : 0);
    eclairage[i] = vers565({g.r * f, g.g * f, g.b * f});
  }
  Rvb b = lumiere(BOULE_JOUR, BOULE_LAMPE);
  for (int i = 0; i < W * H; i++) {
    float f = volume[i] / 255.0f;
    fondTab[i] = vers565({b.r * f, b.g * f, b.b * f});
  }
  Rvb r = lumiere(REPERE_JOUR, {REPERE_JOUR.r * 0.8f, REPERE_JOUR.g * 0.8f, REPERE_JOUR.b * 0.8f});
  couleurRepere = vers565(r);
}

void preparerFond() {
  fondTab = new uint16_t[W * H];
  volume = new uint8_t[W * H];
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      float dx = (x + 0.5f - CX) / 64.0f, dy = (y + 0.5f - CY) / 64.0f;
      float d2 = dx * dx + dy * dy;
      volume[y * W + x] = (uint8_t)(255 * (d2 < 1 ? 0.2f + 0.8f * sqrtf(1 - d2) : 0.2f));
    }
  preparerEclairage();
}

// Repère vertical, fixé au boîtier : il ne penche pas avec la rose
void repere(int ya, int yb) {
  for (int y = ya; y <= yb; y++) {
    point(CX - 1, y, couleurRepere);
    point(CX, y, couleurRepere);
  }
}

void boitier() {
  memcpy(fb, fondTab, W * H * sizeof(uint16_t));
  repere(0, H - 1);
}

// La rose est d'abord dessinée à plat dans une bande (opacité de 0 à 255), plus large
// que l'écran pour remplir les coins quand elle penche ; puis chaque point de l'écran va
// y chercher sa valeur, après rotation (inclinaison) et décalage (assiette).
const int MARGE = 24;
const int BANDE_W = W + 2 * MARGE, BANDE_H = FENETRE_H;
const int BP = BANDE_W + 2;            // bande entourée d'une bordure vide d'un pixel
uint8_t bande[(BANDE_H + 2) * BP];

static inline void encrer(int x, int y, float a) {    // x en coordonnées d'écran (à plat)
  x += MARGE;
  if (x < 0 || x >= BANDE_W || y < 0 || y >= BANDE_H || a <= 0.004f) return;
  uint8_t& v = bande[(y + 1) * BP + x + 1];
  int n = v + (int)((255 - v) * fminf(a, 1.0f));      // superposition de deux encres
  v = n > 255 ? 255 : n;
}

// Trait vertical de largeur l à l'abscisse x, toutes deux fractionnaires
void traitBande(float x, float l, int ya, int yb) {
  for (int col = (int)floorf(x); col <= (int)floorf(x + l); col++) {
    float part = fminf(col + 1, x + l) - fmaxf(col, x);
    for (int y = ya; y <= yb; y++) encrer(col, y, part);
  }
}

// Étiquette lissée centrée sur cx, haut en y, tassée en largeur par sx
void poserBande(const Etiquette* e, float cx, int y, float sx) {
  if (!e || sx <= 0.05f) return;
  float larg = e->largeur * sx, xl = cx - larg / 2;
  for (int X = (int)floorf(xl); X <= (int)floorf(xl + larg); X++) {
    float s0 = (fmaxf(X, xl) - xl) / sx, s1 = (fminf(X + 1, xl + larg) - xl) / sx;
    if (s1 <= s0) continue;
    for (int r = 0; r < e->hauteur; r++) {
      const uint8_t* ligne = e->opacite + r * e->largeur;
      float somme = 0;
      for (int k = (int)s0; k < e->largeur && k < s1; k++)
        somme += (fminf(k + 1, s1) - fmaxf(k, s0)) * ligne[k];
      encrer(X, y + r, somme * sx / 255.0f);
    }
  }
}

// Le tambour à plat, comme celui du 146 dans X-Plane : un trait tous les 10° en haut
// (plus long tous les 30°), chiffres hauts et étroits tous les 30° dessous (3 = 30°),
// tassés vers les bords du cylindre. Lu par l'arrière : les caps plus grands sont à
// gauche du repère.
void tambour(float cap) {
  memset(bande, 0, sizeof(bande));
  for (int m = 0; m < 360; m += 10) {
    float d = ecart(m - cap);
    if (fabsf(d) > 80) continue;
    float a = d * DEG_TO_RAD;
    float f = cosf(a);
    float x = CX - RAYON * sinf(a);                // fractionnaire : glissement continu
    int longueur = (m % 30 == 0) ? 13 : 8;
    float epaisseur = ((m % 30 == 0) ? 3.0f : 2.0f) * fmaxf(f, 0.5f);
    traitBande(x - epaisseur / 2, epaisseur, 3, 2 + longueur);
    if (m % 30 == 0) {
      char t[4];
      if (m == 0) strcpy(t, "N");
      else if (m == 90) strcpy(t, "E");
      else if (m == 180) strcpy(t, "S");
      else if (m == 270) strcpy(t, "W");
      else snprintf(t, sizeof(t), "%d", m / 10);
      poserBande(etiquette(t), x, 20, 0.85f * f);  // 28 px de haut, affinées
    }
  }
}

// Lignes de l'écran que la rose recouvre, penchée de roulis et décalée de tangage
void lignesRose(float roulis, float tangage, int& ya, int& yb) {
  float a = roulis * DEG_TO_RAD;
  float decal = 64.0f * sinf(tangage * DEG_TO_RAD);
  float ext = BANDE_H / 2.0f * fabsf(cosf(a)) + BANDE_W / 2.0f * fabsf(sinf(a)) + 2;
  ya = max(0, (int)floorf(CY + decal - ext));
  yb = min(H - 1, (int)ceilf(CY + decal + ext));
}

// Lignes ya à yb de l'écran : fond, rose penchée et décalée, repère. En virage à droite
// la rose, restée horizontale, paraît tournée vers la gauche (côté droit plus haut) ; nez
// haut, elle descend dans la boule.
void composer(float roulis, float tangage, int ya, int yb) {
  float a = roulis * DEG_TO_RAD, c = cosf(a), s = sinf(a);
  float decal = 64.0f * sinf(tangage * DEG_TO_RAD);
  // virgule fixe 16.16 ; on avance d'un pixel de l'écran : la rose avance de (c, s)
  const int32_t dbx = (int32_t)lroundf(c * 65536), dby = (int32_t)lroundf(s * 65536);
  for (int y = ya; y <= yb; y++) {
    float dy = y + 0.5f - CY - decal, dx = 0.5f - CX;          // pixel x = 0
    float u = dx * c - dy * s, v = dx * s + dy * c;            // point de la rose, à plat
    // position dans la bande (bordure comprise), centre du pixel
    int32_t bx = (int32_t)lroundf((u + CX + MARGE - 0.5f + 1) * 65536);
    int32_t by = (int32_t)lroundf((v + BANDE_H / 2.0f - 0.5f + 1) * 65536);
    uint16_t* ligne = fb + y * W;
    const uint16_t* fonds = fondTab + y * W;
    for (int x = 0; x < W; x++, bx += dbx, by += dby) {
      int x0 = bx >> 16, y0 = by >> 16;
      uint16_t px = fonds[x];
      if ((unsigned)x0 < (unsigned)(BP - 1) && (unsigned)y0 < (unsigned)(BANDE_H + 1)) {
        uint32_t fx = (bx >> 8) & 0xFF, fy = (by >> 8) & 0xFF;
        const uint8_t* p0 = bande + y0 * BP + x0;
        uint32_t haut = p0[0] * (256 - fx) + p0[1] * fx;
        uint32_t bas = p0[BP] * (256 - fx) + p0[BP + 1] * fx;
        uint32_t al = (haut * (256 - fy) + bas * fy) >> 16;   // opacité 0 à 255
        if (al > 1) {
          int iu = x0 - 1 - MARGE - CX + ECLAIRAGE_W / 2;      // éclairage du cylindre
          uint16_t e = eclairage[iu < 0 ? 0 : iu >= ECLAIRAGE_W ? ECLAIRAGE_W - 1 : iu];
          int r = (px >> 11) + ((((e >> 11) - (px >> 11)) * (int)al) >> 8);
          int g = ((px >> 5) & 0x3F) + (((((e >> 5) & 0x3F) - ((px >> 5) & 0x3F)) * (int)al) >> 8);
          int b = (px & 0x1F) + ((((e & 0x1F) - (px & 0x1F)) * (int)al) >> 8);
          px = (r << 11) | (g << 5) | b;
        }
      }
      ligne[x] = px;
    }
  }
  repere(ya, yb);
}

// État ****************************************************************************
enum Etat { E_WIFI, E_IOCP, E_ATTENTE, E_PRET };
Etat etat = E_WIFI;
float cible = NAN, affiche = NAN;      // cap reçu, cap dessiné (degrés)
float cibleRoulis = 0, cibleTangage = 0, vuRoulis = 0, vuTangage = 0;
float cibleLampe = 0, cibleJour = 1;   // éclairage : sans ces valeurs, compas de jour
int avantA = FENETRE_Y, avantB = FENETRE_Y + FENETRE_H - 1;   // lignes de l'image précédente

void ecranEtat() {
  boitier();
  if (etat == E_PRET) {
    tambour(affiche);
    lignesRose(vuRoulis, vuTangage, avantA, avantB);
    composer(vuRoulis, vuTangage, avantA, avantB);
  } else {
    for (int y = FENETRE_Y; y < FENETRE_Y + FENETRE_H; y++)     // pas de repère derrière
      for (int x = 0; x < W; x++) fb[y * W + x] = fondTab[y * W + x];   // le message
    const Etiquette* e = etiquette(etat == E_WIFI ? "WIFI" : etat == E_IOCP ? "PEPIT ?" : "ATTENTE");
    if (e) poser(e, CX, FENETRE_Y + (FENETRE_H - e->hauteur) / 2, 1.0f, TEXTE);
  }
  if (etat == E_IOCP) texte("192.168.1.20:8092", CX, 100, 1, 1, TEXTE);
  envoyerLignes(0, H - 1);
}

// IOCP ****************************************************************************
void connecterIOCP() {
  etat = E_IOCP;
  ecranEtat();
  while (!client.connect(serveriocp, PORT_IOCP)) {
    Serial.println("Pepit (serveur IOCP) injoignable");
    for (int i = 0; i < 20; i++) {                 // 2 s, en restant joignable en OTA
      ArduinoOTA.handle();
      delay(100);
    }
  }
  Serial.print("connecté à ");
  Serial.println(client.remoteIP());
  client.printf("Arn.Inicio:%d:%d:%d:%d:%d:\r\n", VAR_CAP, VAR_ROULIS, VAR_TANGAGE,
                VAR_LAMPE, VAR_JOUR);
  ligne = "";
  etat = isnan(cible) ? E_ATTENTE : E_PRET;
  ecranEtat();
}

// « Arn.Resp:230=2735:231=-152: » → cap, inclinaison… ; « Arn.Vivo: » → réponse
void traiterLigne(const String& l) {
  if (l.indexOf("Vivo:") >= 0) {
    client.println("Arn.Vivo:");
    return;
  }
  int pos = l.indexOf("Resp:");
  if (pos < 0) return;
  pos += 5;
  while (pos < (int)l.length()) {
    int egal = l.indexOf('=', pos);
    if (egal < 0) break;
    int fin = l.indexOf(':', egal);
    if (fin < 0) fin = l.length();
    int numero = l.substring(pos, egal).toInt();
    long v = l.substring(egal + 1, fin).toInt();
    if (numero == VAR_CAP) {
      v %= 3600;
      if (v < 0) v += 3600;
      cible = v / 10.0f;
    } else if (numero == VAR_ROULIS) {
      cibleRoulis = EFFET * constrain(v / 10.0f, -BUTEE, BUTEE);    // la rose bute à 18°
    } else if (numero == VAR_TANGAGE) {
      cibleTangage = EFFET * constrain(v / 10.0f, -BUTEE, BUTEE);
    } else if (numero == VAR_LAMPE) {
      cibleLampe = constrain(v / 100.0f, 0.0f, 1.0f);
    } else if (numero == VAR_JOUR) {
      cibleJour = constrain(v / PLEIN_JOUR, 0.0f, 1.0f);
    }
    pos = fin + 1;
  }
}

void lireIOCP() {
  if (!client.connected()) {
    client.stop();
    connecterIOCP();
    return;
  }
  while (client.available()) {
    char c = client.read();
    if (c == '\n') {
      traiterLigne(ligne);
      ligne = "";
    } else if (c != '\r' && ligne.length() < 200) {
      ligne += c;
    }
  }
}

// Programme ***********************************************************************
void setup() {
  Serial.begin(115200);
  preparerFond();
  ecranInit();
  etat = E_WIFI;
  uint32_t t0 = micros();
  ecranEtat();
  Serial.printf("écran complet envoyé en %lu ms\n", (unsigned long)((micros() - t0) / 1000));
  t0 = micros();                                   // et une image de la rose penchée
  tambour(123.4f);
  composer(15, 5, 0, H - 1);
  Serial.printf("rose penchée calculée en %lu ms\n", (unsigned long)((micros() - t0) / 1000));
  ecranEtat();

  WiFi.mode(WIFI_STA);
  WiFi.setHostname(HOST);
  if (!WiFi.config(ip, gateway, subnet, dns1, dns2)) Serial.println("adresse fixe refusée");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.waitForConnectResult() != WL_CONNECTED) {
    Serial.println("wifi : échec, nouvel essai");
    delay(5000);
    ESP.restart();
  }
  Serial.print("wifi : ");
  Serial.println(WiFi.localIP());
  ArduinoOTA.setHostname(HOST);
  ArduinoOTA.begin();
  connecterIOCP();
}

void loop() {
  static uint32_t avant = millis(), mesure = millis();
  static uint32_t images = 0, travail = 0;
  ArduinoOTA.handle();
  lireIOCP();

  uint32_t maintenant = millis();
  float dt = (maintenant - avant) / 1000.0f;
  if (dt < 0.02f) return;                          // au plus 50 images par seconde
  avant = maintenant;
  if (maintenant - mesure > 5000) {                // cadence, sur le port série
    if (images) Serial.printf("%.1f images/s, %lu ms par image\n", images * 1000.0f /
                              (maintenant - mesure), (unsigned long)(travail / images));
    mesure = maintenant;
    images = travail = 0;
  }
  if (isnan(cible)) return;
  if (etat != E_PRET) {                            // première valeur reçue
    etat = E_PRET;
    affiche = cible;
    lampe = cibleLampe;
    jour = cibleJour;
    preparerEclairage();
    vuRoulis = cibleRoulis;
    vuTangage = cibleTangage;
    ecranEtat();
    return;
  }
  // la rose rejoint les valeurs reçues en douceur : cap en ~0,1 s (par le plus court
  // chemin), inclinaison et assiette en AMORTI secondes (le liquide amortit)
  float pas = ecart(cible - affiche) * (1 - expf(-dt / 0.08f));
  float pasR = (cibleRoulis - vuRoulis) * (1 - expf(-dt / AMORTI));
  float pasT = (cibleTangage - vuTangage) * (1 - expf(-dt / AMORTI));
  // la lumière change en fondu (~0,3 s) : couleurs recalculées, écran entier renvoyé
  float pasL = (cibleLampe - lampe) * (1 - expf(-dt / 0.3f));
  float pasJ = (cibleJour - jour) * (1 - expf(-dt / 0.3f));
  if (fabsf(pasL) > 0.002f || fabsf(pasJ) > 0.002f) {
    lampe += pasL;
    jour += pasJ;
    if (fabsf(cibleLampe - lampe) < 0.004f) lampe = cibleLampe;
    if (fabsf(cibleJour - jour) < 0.004f) jour = cibleJour;
    preparerEclairage();
    affiche = fmodf(affiche + pas + 360.0f, 360.0f);
    vuRoulis += pasR;
    vuTangage += pasT;
    ecranEtat();
    return;
  }
  if (fabsf(pas) < 0.01f && fabsf(pasR) < 0.02f && fabsf(pasT) < 0.02f) return;
  uint32_t debut = millis();
  if (fabsf(pas) >= 0.01f) {
    affiche = fmodf(affiche + pas + 360.0f, 360.0f);
    tambour(affiche);
  }
  vuRoulis += pasR;
  vuTangage += pasT;
  int ya, yb;
  lignesRose(vuRoulis, vuTangage, ya, yb);
  int a = min(ya, avantA), b = max(yb, avantB);    // effacer aussi l'image précédente
  composer(vuRoulis, vuTangage, a, b);
  envoyerLignes(a, b);
  avantA = ya;
  avantB = yb;
  images++;
  travail += millis() - debut;
}
