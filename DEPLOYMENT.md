# Guide de Déploiement — Saphil House

Le site est un site statique moderne, ultra-rapide et optimisé (HTML5, Tailwind CSS, Lucide Icons, Vanilla JS, MP4 H.264 Full HD). Aucun backend serveur complexe n'est requis.

---

## Option 1 : Déploiement en 1 clic sur Netlify (Recommandé)

1. Rendez-vous sur [app.netlify.com/drop](https://app.netlify.com/drop) (gratuit).
2. Glissez-déposez l'intégralité du dossier `Saphil House`.
3. En moins de 30 secondes, votre site est en ligne avec un certificat SSL sécurisé (`https://`), CDN mondial et prise en charge automatique de `netlify.toml`.
4. Vous pouvez ensuite lier votre nom de domaine personnalisé (ex: `saphilhouse.com`).

---

## Option 2 : Déploiement sur Vercel

1. Installez le CLI Vercel (`npm i -g vercel`) ou importez le projet via [vercel.com](https://vercel.com).
2. Lancez simplement :
   ```bash
   vercel
   ```
3. Le fichier `vercel.json` configuré prend en charge le cache vidéo et les URLs propres.

---

## Option 3 : GitHub Pages

1. Créez un dépôt sur GitHub et poussez les fichiers :
   ```bash
   git init
   git add .
   git commit -m "Initial release Saphil House"
   git branch -M main
   git remote add origin https://github.com/votre-compte/saphil-house.git
   git push -u origin main
   ```
2. Dans **Settings > Pages** sur GitHub, choisissez la branche `main` et le dossier `/ (root)`.
3. Le fichier `.nojekyll` présent à la racine garantit le bon chargement des vidéos et polices.

---

## Option 4 : Hébergeur classique (cPanel / FTP / Hostinger / OVH)

1. Connectez-vous à votre client FTP (FileZilla ou gestionnaire de fichiers cPanel).
2. Transférez tous les fichiers du dossier dans le répertoire `public_html/` ou `www/`.
3. Vérifiez que les permissions des dossiers `assets/` sont en `755` et les fichiers en `644`.

---

## Fichiers clés pour le SEO et l'indexation :
- `sitemap.xml` : Plan de site pour Google Search Console.
- `robots.txt` : Directives pour les robots d'indexation.
- `404.html` : Page d'erreur personnalisée au design Saphil House.
- `mentions-legales.html` : Conformité légale Burkina Faso.
- `politique-confidentialite.html` : Protection des données (CIL / RGPD).
- `conditions-generales.html` : Modalités de séjour et règlement intérieur.
- `contact.html` : Page dédiée aux coordonnées et conciergerie H24.
