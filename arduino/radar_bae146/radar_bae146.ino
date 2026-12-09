// Radar météo du BAe 146 : Arduino Mega 2560 + écran ST7796S 480 x 320 (shield 8 bits),
// relié à Pepit par le câble USB (115 200 bauds).
//
// Le radar est dessiné comme celui du 146 (Sperry) : secteur de ±60°, quatre arcs de
// distance, l'avion en bas au centre, échos vert, jaune, rouge, magenta. Pepit calcule
// l'image à partir de la météo d'X-Plane (pepit/logic/weather_radar.py) et n'envoie que
// les lignes de cellules (4 x 4 pixels) qui ont changé ; la carte ne fait que dessiner.
// Format des trames : pepit/hw/radar_card.py. Chaque trame reçue est acquittée (ACK).
//
// Le même écran sert aussi de page (le GNS 430 du C172, pepit/logic/page_gns430.py) :
// Pepit y place textes et rectangles (trames K, R, T) ; une trame du radar (P, L, E)
// ramène l'écran au radar.
#include "ecran.h"
#include "police.h"

const int CELLULE = 4, COLONNES = 120, LIGNES = 80;
const long CX = 240, CY = 304, RAYON = 280;        // antenne, portée maximale (pixels)
const uint8_t ACK = 0x06, NAK = 0x15;

const uint16_t NOIR = 0, ARC = rgb(40, 110, 200), TEXTE_ARC = rgb(90, 160, 230),
               VERT = rgb(0, 200, 0), JAUNE = rgb(230, 220, 0), ROUGE = rgb(230, 0, 0),
               MAGENTA = rgb(230, 0, 230), BLANC = rgb(255, 255, 255), CYAN = rgb(0, 220, 220),
               GRIS = rgb(120, 120, 120);
const uint16_t COULEURS[5] = {NOIR, VERT, JAUNE, ROUGE, MAGENTA};

uint8_t niveaux[LIGNES][COLONNES / 2];             // ce qui est affiché, 2 cellules par octet
uint8_t tracees[LIGNES][COLONNES / 8];             // cellules qui portent un arc ou un bord
uint16_t portee = 0;
uint8_t mode = 0xFF;                               // 0 OFF, 1 STBY, 2 WX, 3 CYC, 4 MAP ; inconnu
int16_t tilt = 0x7FFF;                             // dixièmes de degré ; 0x7FFF : inconnu
const char* const NOMS_MODES[] = {"OFF", "STBY", "WX", "CYC", "MAP"};

// ---------------------------------------------------------------- arcs et bords
// Un point fait partie du tracé fixe s'il est à moins d'un demi-pixel d'un arc (quart,
// moitié, trois quarts et totalité de la portée) ou d'un bord du secteur (±60°).
const long ANNEAUX[4] = {RAYON / 4, RAYON / 2, 3 * RAYON / 4, RAYON};

static inline bool trace(long dx, long dy) {
  if (dy <= 0) return false;
  long ax = labs(dx);
  if (ax * 1000 > dy * 1732 + 1000) return false;      // hors du secteur (marge d'un pixel)
  long r2 = ax * ax + dy * dy;
  if (r2 > (RAYON + 1) * (RAYON + 1)) return false;
  if (labs(ax * 500 - dy * 866) < 500) return true;      // bord à ±60° : distance < 1/2 pixel
  if (ax * 1000 > dy * 1732) return false;               // arcs : dans le secteur seulement
  for (uint8_t i = 0; i < 4; i++) {
    long a = ANNEAUX[i];
    if (labs(r2 - a * a) < a) return true;               // |r - a| < 1/2 pixel
  }
  return false;
}

// La cellule peut-elle contenir du tracé ? (test sur ses coins : évite le calcul point
// par point pour la plupart des cellules)
bool celluleTracee(int x0, int y0) {
  long rmin = 0x7FFFFFFF, rmax = 0;
  long bmin = 0x7FFFFFFF, bmax = -0x7FFFFFFF;
  for (uint8_t k = 0; k < 4; k++) {
    long dx = x0 + (k & 1) * CELLULE - CX, dy = CY - (y0 + (k >> 1) * CELLULE);
    long r2 = dx * dx + dy * dy;
    rmin = min(rmin, r2); rmax = max(rmax, r2);
    long b = labs(dx) * 500 - dy * 866;
    bmin = min(bmin, b); bmax = max(bmax, b);
  }
  for (uint8_t i = 0; i < 4; i++) {
    long a = ANNEAUX[i];
    if (a * a + a >= rmin && a * a - a <= rmax) return true;
  }
  return bmin <= 3000 && bmax >= -3000;
}

void preparerTrace() {                              // une fois, au démarrage
  for (int row = 0; row < LIGNES; row++)
    for (int col = 0; col < COLONNES; col++)
      if (celluleTracee(col * CELLULE, row * CELLULE)) tracees[row][col >> 3] |= 1 << (col & 7);
}

static inline bool estTracee(int row, int col) {
  return tracees[row][col >> 3] & (1 << (col & 7));
}

void dessinerCellule(int row, int col, uint8_t n) {
  int x0 = col * CELLULE, y0 = row * CELLULE;
  uint16_t c = n < 5 ? COULEURS[n] : BLANC;
  if (!estTracee(row, col)) {
    remplir(x0, y0, CELLULE, CELLULE, c);
    return;
  }
  fenetre(x0, y0, x0 + CELLULE - 1, y0 + CELLULE - 1);
  for (int y = y0; y < y0 + CELLULE; y++)
    for (int x = x0; x < x0 + CELLULE; x++) {
      uint16_t p = trace(x - CX, CY - y) ? ARC : c;
      octet(p >> 8); octet(p);
    }
}

// ---------------------------------------------------------------- texte
// Caractère inconnu : « ? » (sa place dans CARACTERES)
const uint8_t INCONNU = 39;

// Chaque caractère d'un seul bloc (6 x 7 points, agrandis `taille` fois), ses pixels
// envoyés à la suite : bien plus rapide qu'un rectangle par point
void texte(const char* s, int x, int y, uint8_t taille, uint16_t c, uint16_t fond = NOIR) {
  Couleur kc, kf;
  preparer(c, kc);
  preparer(fond, kf);
  for (; *s; s++, x += 6 * taille) {
    const char* p = strchr(CARACTERES, *s);
    uint8_t idx = p ? p - CARACTERES : INCONNU;
    fenetre(x, y, x + 6 * taille - 1, y + 7 * taille - 1);
    for (uint8_t row = 0; row < 7; row++) {
      uint8_t bits = pgm_read_byte(&POLICE[idx][row]);
      for (uint8_t r = 0; r < taille; r++)
        for (uint8_t col = 0; col < 6; col++) {
          const Couleur& k = (col < 5 && ((bits >> (4 - col)) & 1)) ? kc : kf;
          for (uint8_t t = 0; t < taille; t++) pixel(k);
        }
    }
  }
}

void avion() {                                        // symbole de l'avion, à l'antenne
  remplir(CX - 1, CY - 14, 3, 16, BLANC);
  remplir(CX - 11, CY - 7, 23, 3, BLANC);
  remplir(CX - 5, CY + 1, 11, 2, BLANC);
}

void legendes() {
  remplir(330, 0, 150, 30, NOIR);
  remplir(0, 0, 110, 20, NOIR);
  remplir(0, 290, 110, 30, NOIR);
  remplir(400, 290, 80, 30, NOIR);
  if (mode == 0) return;                              // OFF : écran noir
  if (portee == 0) {
    texte("PEPIT ?", 4, 4, 2, GRIS);
    return;
  }
  char t[10];
  bool test = portee == 0xFFFF;                       // bouton RANGE sur TEST : mire
  if (test) strcpy(t, "TEST");
  else snprintf(t, sizeof(t), "%u", portee);
  int large = strlen(t) * 6 * 3;
  texte(t, 476 - large, 4, 3, CYAN);                  // portée, en haut à droite
  if (test) texte("TEST", 6, 4, 3, CYAN);
  if (mode < 5) texte(NOMS_MODES[mode], 6, 296, 3, mode == 1 ? GRIS : VERT);
  if (tilt != 0x7FFF) {                               // tilt, en bas à droite
    int d = (tilt >= 0 ? tilt + 5 : tilt - 5) / 10;   // arrondi au degré
    snprintf(t, sizeof(t), "%s%d^", d > 0 ? "+" : "", d);
    texte(t, 476 - strlen(t) * 6 * 2, 300, 2, CYAN);
  }
  for (uint8_t i = 0; i < 3; i++) {                   // distances des arcs, hors du secteur
    long a = ANNEAUX[i];
    remplir(CX + a * 866 / 1000 + 8, CY - a / 2 - 2, 4 * 12, 14, NOIR);
    if (test) continue;                               // mire : pas de distances
    snprintf(t, sizeof(t), "%u", (unsigned)(portee * (i + 1) / 4));
    texte(t, CX + a * 866 / 1000 + 8, CY - a / 2 - 2, 2, TEXTE_ARC);
  }
}

// Écran vierge : tout en noir d'un coup, puis les arcs et bords (sauf en OFF : tout noir)
void toutRedessiner() {
  remplir(0, 0, LARGEUR, HAUTEUR, NOIR);
  memset(niveaux, 0, sizeof(niveaux));
  if (mode == 0) return;
  for (int row = 0; row < LIGNES; row++)
    for (int col = 0; col < COLONNES; col++)
      if (estTracee(row, col)) dessinerCellule(row, col, 0);
  avion();
  legendes();
}

// Effacer les échos : seules les cellules qui en avaient un sont repeintes
void effacerEchos() {
  for (int row = 0; row < LIGNES; row++)
    for (int i = 0; i < COLONNES / 2; i++) {
      uint8_t v = niveaux[row][i];
      if (!v) continue;
      if (v >> 4) dessinerCellule(row, 2 * i, 0);
      if (v & 0x0F) dessinerCellule(row, 2 * i + 1, 0);
      niveaux[row][i] = 0;
    }
}

// ---------------------------------------------------------------- trames
void ligne(const uint8_t* d) {
  uint8_t row = d[0];
  if (row >= LIGNES) return;
  for (uint8_t i = 0; i < COLONNES / 2; i++) {
    uint8_t nouveau = d[1 + i], ancien = niveaux[row][i];
    if (nouveau == ancien) continue;
    if ((nouveau >> 4) != (ancien >> 4)) dessinerCellule(row, 2 * i, nouveau >> 4);
    if ((nouveau & 0x0F) != (ancien & 0x0F)) dessinerCellule(row, 2 * i + 1, nouveau & 0x0F);
    niveaux[row][i] = nouveau;
  }
}

uint8_t etat = 0, type = 0, longueur = 0, recus = 0, somme = 0;
uint8_t donnees[64];
bool page = false;                                 // l'écran montre une page, pas le radar

static inline uint16_t mot(const uint8_t* d) { return ((uint16_t)d[0] << 8) | d[1]; }

void traiterPage() {
  if (type == 'K' && longueur == 2) {
    page = true;
    remplir(0, 0, LARGEUR, HAUTEUR, mot(donnees));
  } else if (!page) {
    return;                                        // dessin de page sans « K » : ignoré
  } else if (type == 'R' && longueur == 10) {
    remplir(mot(donnees), mot(donnees + 2), mot(donnees + 4), mot(donnees + 6), mot(donnees + 8));
  } else if (type == 'T' && longueur > 9) {
    char t[56];
    uint8_t n = min((int)longueur - 9, (int)sizeof(t) - 1);
    memcpy(t, donnees + 9, n);
    t[n] = 0;
    texte(t, mot(donnees), mot(donnees + 2), donnees[4], mot(donnees + 5), mot(donnees + 7));
  }
}

void traiter() {
  if (type == 'K' || type == 'R' || type == 'T') {
    traiterPage();
    return;
  }
  if (page) {                                      // retour au radar : écran refait
    page = false;
    toutRedessiner();
  }
  if (type == 'L' && longueur == 61) {
    if (mode != 0) ligne(donnees);
  } else if (type == 'P' && longueur == 5) {
    portee = ((uint16_t)donnees[0] << 8) | donnees[1];
    tilt = (int16_t)(((uint16_t)donnees[3] << 8) | donnees[4]);
    bool basculeOff = (donnees[2] == 0) != (mode == 0);
    mode = donnees[2];
    if (basculeOff) toutRedessiner();                 // entrée ou sortie du mode OFF
    else legendes();
  } else if (type == 'E') effacerEchos();
}

void lire() {
  while (Serial.available()) {
    uint8_t b = Serial.read();
    switch (etat) {
      case 0: etat = (b == 0xA5) ? 1 : 0; break;
      case 1: etat = (b == 0x5A) ? 2 : (b == 0xA5 ? 1 : 0); break;
      case 2: type = b; etat = 3; break;
      case 3:
        longueur = b; recus = 0; somme = 0;
        etat = longueur > sizeof(donnees) ? 0 : (longueur ? 4 : 5);
        break;
      case 4:
        donnees[recus++] = b; somme ^= b;
        if (recus == longueur) etat = 5;
        break;
      case 5:
        etat = 0;
        if (b == somme) { traiter(); Serial.write(ACK); }
        else Serial.write(NAK);
        break;
    }
  }
}

void setup() {
  Serial.begin(115200);
  ecranInit();
  preparerTrace();
  toutRedessiner();
  Serial.println(F("PEPIT RADAR 1.0"));
}

void loop() {
  lire();
}
