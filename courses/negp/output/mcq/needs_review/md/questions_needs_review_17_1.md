# Multiple Choice Questions
Total: 10
Generated: 2026-01-07T21:17:13.552221

---

## Question 1 (ID: q_0002)

Vous conseillez Guy, 58 ans, qui envisage d'utiliser un service de robo-conseil fondé sur l'apprentissage automatique pour estimer les rendements futurs d'un portefeuille en vue de sa retraite dans 7 ans. Vous disposez de séries historiques d'indicateurs économiques et des rendements passés des actifs (étiquetés), mais pour quelques classes d'actifs récentes les étiquettes sont limitées. Quel type d'apprentissage conviendrait le mieux pour entraîner un modèle destiné à prédire directement les rendements futurs à partir des indicateurs, et pourquoi?

**A.** Apprentissage supervisé : on entraîne un modèle avec des paires entrée–sortie étiquetées (indicateurs en entrée et rendements passés en sortie) afin de prédire des rendements futurs sur de nouvelles entrées.
**B.** Apprentissage non supervisé : on utilise des données sans étiquettes pour détecter des regroupements ou des régimes de marché sans prédire explicitement des rendements étiquetés.
**C.** Apprentissage par renforcement : l'algorithme apprend en recevant des récompenses après des actions, optimisant une politique séquentielle dans un environnement de décisions.
**D.** Apprentissage semi-supervisé : on combine quelques données étiquetées avec un grand volume non étiqueté pour améliorer la prédiction lorsque les étiquettes sont rares pour certaines classes d'actifs.

**Correct Answer:** A

**Explanation:** A est correcte

A est correcte : L'apprentissage supervisé est la méthode appropriée lorsque l'objectif est de prédire une variable cible (ici les rendements futurs) à partir d'exemples étiquetés. Les séries historiques fournissent des paires entrée (indicateurs économiques, caractéristiques des actifs) et sortie (rendements passés) que le modèle peut utiliser pour apprendre la relation input→output. Cette approche permet de valider la performance (séparer ensembles d'entraînement et de test), d'estimer l'erreur de prédiction et d'ajuster l'algorithme pour la tâche spécifique de prévision des rendements.

Pourquoi C est incorrecte : L'apprentissage par renforcement optimise une politique via récompenses en interaction séquentielle avec un environnement (utile pour stratégies de trading ou d'allocation dynamiques), mais il n'est pas la meilleure méthode pour apprendre directement une fonction de prédiction des rendements à partir de paires entrée–sortie étiquetées.

Pourquoi B est incorrecte : L'apprentissage non supervisé sert à découvrir des structures, regroupements ou régimes dans des données non étiquetées (utile pour segmentation ou détection de regimes de marché), mais il ne produit pas directement un modèle pour prédire des rendements étiquetés sans étapes supplémentaires d'association à des cibles.

Pourquoi D est incorrecte : L'apprentissage semi-supervisé est pertinent si les étiquettes sont très rares ou coûteuses à obtenir — il peut tirer parti d'un grand volume de données non étiquetées pour améliorer la performance. Cependant, dans un cas où des séries historiques étiquetées existent pour la plupart des actifs et que l'objectif est une prédiction directe, l'apprentissage supervisé reste la méthode de choix ; semi-supervisé devient une option secondaire seulement si l'étiquette manque substantiellement pour les classes d'actifs critiques.

---

## Question 2 (ID: q_0003)

Un client de 58 ans envisage d'acheter un FNB à bêta intelligent pour compléter son portefeuille avant la retraite prévue dans 5 ans. Il a une tolérance au risque modérée, souhaite un revenu régulier et privilégie la préservation du capital en cas de baisse des marchés. L'information fiscale et le montant exact du revenu souhaité ne sont pas encore précisés. Quel critère de pondération de facteurs conviendrait le mieux pour sélectionner un FNB à bêta intelligent dans ce cas ?

**A.** Inclinaison momentum avec rotation fréquente des titres pour profiter des tendances et maximiser les gains à court terme.
**B.** Combinaison low‑volatility et quality assortie d'une sélection de titres à rendement de dividendes soutenable pour revenu et protection à la baisse.
**C.** Inclinaison value et small‑cap pour capter la prime historique de rendement, en acceptant une volatilité plus élevée à court terme.
**D.** Privilégier titres au plus haut rendement de dividendes du marché, sans exiger de filtres stricts sur la qualité ou la volatilité.

**Correct Answer:** B

**Explanation:** B est correcte

Pourquoi C est incorrecte : L'Option B applique la prime value/size, qui peut générer surperformance à long terme mais implique souvent une volatilité et un risque de baisse plus élevés à court terme. Pour un client à horizon de 5 ans cherchant revenu et préservation du capital, privilégier small‑caps ou value expose à un risque de perte en cas de repli du marché, ce qui ne répond pas bien à la contrainte de préservation.

Pourquoi A est incorrecte : L'Option A mise sur le momentum et la rotation fréquente; bien que pertinente pour capter des tendances, le momentum peut être procyclique et accentuer la volatilité lors d'inversions de marché. Pour un investisseur proche de la retraite avec besoin de revenu stable, une stratégie très dynamique augmente le risque de réaliser des pertes au mauvais moment.

Pourquoi D est incorrecte : L'Option D se concentre sur le rendement de dividendes brut sans filtrer la qualité ou la durabilité du dividende. Cela peut conduire à des « yield traps » (entreprises à haut rendement mais fragiles) et à des baisses de capital si les dividendes sont réduits. L'absence de critères de qualité ou de faible volatilité rend cette approche inappropriée pour la préservation du capital.

Pourquoi B est correcte : L'Option C combine des facteurs qui réduisent l'exposition à la baisse (low‑volatility) et favorisent la résilience financière (quality), tout en ciblant des dividendes soutenables pour le revenu. Cette combinaison correspond au compromis requis par le client (revenu + protection) et tient compte de l'horizon de 5 ans et de la tolérance modérée, contrairement aux approches purement axées sur rendement maximal ou rotation élevée.

---

## Question 3 (ID: q_0005)

Vous conseillez une équipe de gestion de portefeuille qui veut automatiser l’analyse de sentiment ESG à partir de transcriptions d’appels aux investisseurs, d’articles et de publications sur les réseaux sociaux afin d’alimenter des signaux pour des FNB à bêta intelligent. L’équipe dispose d’un budget limité et d’un délai serré pour déployer un prototype : quel type de données devrait-elle prioriser pour obtenir rapidement des résultats exploitables tout en conservant la possibilité d’extraire des signaux structurés (p. ex. locuteur, horodatage, source) ?

**A.** Données semi-structurées — contenus textuels accompagnés de métadonnées ou de balises (p. ex. transcriptions horodatées, JSON/HTML avec champs locuteur, source et tags) qui permettent un parsing ciblé pour TLN tout en conservant le texte brut pour l’analyse de sentiment.
**B.** Données strictement structurées (p. ex. tables relationnelles) contenant champs homogènes et valeurs chiffrées, faciles à interroger et agréger mais sans texte libre exploitable pour le traitement du langage naturel.
**C.** Données présentées comme structurées après normalisation complète (p. ex. JSON transformé en tables homogènes), permettant des analyses rapides quantitatives mais risquant de perdre le contexte textuel et les attributs non standard.
**D.** Données non structurées brutes (p. ex. fichiers audio et textes sans métadonnées) qui offrent le contenu complet nécessaire au TLN, mais nécessitent un effort important de nettoyage, d’alignement et d’étiquetage avant utilisation.

**Correct Answer:** A

**Explanation:** A est correcte
- Pourquoi A est correcte : Les données semi-structurées offrent le meilleur compromis dans ce scénario : elles fournissent le texte brut nécessaire au traitement des langues naturelles (TLN) pour l’analyse de sentiments tout en incluant des métadonnées (locuteur, horodatage, source, tags) qui facilitent l’extraction rapide de signaux structurés utiles pour des facteurs d’investissement. Avec un budget et un délai limités, le parsing ciblé des champs existants réduit le travail de prétraitement comparé aux données entièrement non structurées, et préserve le contexte important pour l’ESG.

Pourquoi B est incorrecte : Les données strictement structurées (tables relationnelles) sont faciles à agréger et rapides à exploiter pour des métriques numériques, mais elles manquent généralement du texte libre nécessaire au TLN ; convertir du texte en champs structurés ex post demanderait un étiquetage et une normalisation coûteux, ce qui contredit la contrainte de délai.

Pourquoi D est incorrecte : Les données non structurées brutes contiennent tout le contenu requis pour l’analyse sémantique, mais l’absence de métadonnées impose un nettoyage, une segmentation et un alignement temporel importants (par ex. qui parle, quand), ce qui rallonge le délai et le coût du prototype — un problème dans un contexte de ressources limitées.

Pourquoi C est incorrecte : Normaliser entièrement des formats flexibles en tables homogènes peut accélérer les analyses quantitatives, mais ce processus transforme ou réduit souvent le contexte textuel (phrases, tonalité, nuances) et peut éliminer attributs non standard utiles pour l’ESG. De plus, la normalisation complète prend du temps et peut retarder le déploiement du prototype.

---

## Question 4 (ID: q_0011)

Vous conseillez Marie, qui envisage d'investir long terme dans un FNB à « bêta intelligent ». Deux FNB similaires (même exposition factorielle et même suivi d'indice apparent) affichent des frais de gestion différents. Le gestionnaire du FNB A indique que le fournisseur d'indice reçoit des droits de licence calculés en pourcentage de l'actif sous gestion du FNB. Le fournisseur d'indice du FNB B a reçu, lors du lancement, une commission forfaitaire unique pour la licence. En l'absence d'autres informations chiffrées, quelle conclusion tirez-vous quant à l'alignement des incitations entre l'émetteur du FNB et le fournisseur d'indice, et quel mécanisme est le plus susceptible d'encourager activement le fournisseur d'indice à soutenir la croissance et la diffusion du FNB sur le long terme ?

**A.** Le mécanisme A (droits intégrés au frais de gestion avec une marge fixe) : le fournisseur d'indice est rémunéré indirectement via le frais de gestion de l'émetteur, ce qui crée un alignement permanent.
**B.** Le mécanisme C (droits de licence en pourcentage de l'actif sous gestion) : le fournisseur d'indice voit sa rémunération croître avec l'actif et est donc le plus incité à soutenir la croissance et la diffusion du FNB.
**C.** Le mécanisme B (commission forfaitaire initiale amortie) : la commission initiale incite le fournisseur à assurer la qualité du lancement afin de percevoir sa rémunération, puis l'alignement est secondaire.
**D.** Le mécanisme D (partage des revenus de prêt de titres reversé au fournisseur selon l'activité) : le partage des revenus de prêt crée un lien direct entre l'activité du FNB et la rémunération du fournisseur, donc un fort alignement.

**Correct Answer:** B

**Explanation:** B est correcte

Pourquoi B est correcte : Les droits de licence calculés en pourcentage de l'actif sous gestion signifient que la rémunération du fournisseur d'indice augmente proportionnellement à la croissance des encours du FNB. Cela crée un alignement d'intérêts clair : le fournisseur bénéficie directement de la croissance et a donc un incitatif à maintenir la pertinence, la qualité et la diffusion de l'indice (par exemple en facilitant l'accès, en améliorant la gouvernance de l'indice ou en soutenant le marketing du produit). Ce mécanisme lie les revenus du fournisseur à la réussite commerciale du FNB sur le long terme, ce qui explique pourquoi c'est l'option la plus susceptible d'encourager un soutien actif à la croissance.

Pourquoi A est incorrecte : Cette option confond la structure de rémunération du fournisseur d'indice et celle de l'émetteur. Les frais de gestion facturés par l'émetteur sont prélevés par le gestionnaire du FNB ; ils peuvent intégrer une composante couvrant la licence, mais une « marge fixe » ne garantit pas que le fournisseur d'indice soit rémunéré en fonction de la croissance des encours. En pratique, si la marge est fixe et payée par l'émetteur indépendamment des AUM, le fournisseur n'a pas le même incitatif continu à favoriser la croissance.

Pourquoi C est incorrecte : Une commission forfaitaire initiale amortie récompense le fournisseur au moment du lancement, ce qui peut encourager la qualité au départ (préparation de l'indice, documentation), mais après paiement initial le fournisseur n'a pas d'incitation financière continue liée à l'augmentation des encours. Ainsi, l'alignement d'intérêts sur le long terme est plus faible que pour une rémunération proportionnelle aux actifs.

Pourquoi D est incorrecte : Le partage des revenus de prêt de titres peut produire une rémunération liée à l'activité du FNB, mais en pratique ces revenus proviennent principalement des activités de prêt gérées par l'émetteur ou le prêteur de titres et sont variables selon le marché et la politique de prêt. De plus, il est rare que le fournisseur d'indice reçoive directement une part significative de ces revenus comme mécanisme principal de licence. Par conséquent, ce mécanisme est moins systématiquement aligné avec la croissance des encours que des droits de licence en pourcentage de l'actif.

---

## Question 5 (ID: q_0015)

Un conseiller en gestion de patrimoine rencontre le responsable d'un fonds institutionnel qui affirme : « Nous n'avons pas besoin d'examiner les facteurs ESG ; nous nous concentrons uniquement sur la valorisation financière. » Le client particulier financera des retraites étalées sur 25 ans et demande si le conseiller doit tenir compte des enjeux ESG dans l'analyse des titres. Quelle approche reflète le meilleur jugement professionnel pour intégrer les enjeux ESG dans l'analyse d'investissement du point de vue de la gestion de patrimoine ?

**A.** Intégrer l'évaluation et l'analyse des enjeux ESG matériellement pertinents dans l'analyse financière et la valorisation, car ils peuvent influer sur les risques et la valeur à long terme des placements.
**B.** Se fier principalement aux notations ESG standardisées pour ajuster la valorisation, sans conduite d'une analyse sectorielle de matérialité ni d'un examen propre à l'émetteur.
**C.** Appliquer une politique d'exclusion sectorielle pour gérer l'exposition ESG, en reportant l'évaluation détaillée de l'impact financier spécifique de chaque exclusion à des revues ultérieures.
**D.** Traiter les critères ESG comme un ajustement qualitatif après la valorisation, surtout pour des motifs de réputation, sans changer la modélisation financière.

**Correct Answer:** A

**Explanation:** A est correcte

Pourquoi A est correcte : L'approche appropriée consiste à intégrer les enjeux ESG matériellement pertinents dans l'analyse financière et la valorisation. Les facteurs ESG peuvent affecter les flux de trésorerie projetés, le coût du capital, la probabilité d'événements de gouvernance défavorables ou de passifs environnementaux et, par conséquent, le rendement et le risque à long terme. Pour un client qui finance des décaissements sur 25 ans, ignorer la matérialité ESG risque de sous-estimer des risques structurels (ex: transition énergétique, réglementation, risques opérationnels) et de fausser la sélection et la pondération des titres. Intégrer ces facteurs signifie les incorporer dans les modèles, ajuster les hypothèses et documenter l'impact sur la convenance et l'allocation stratégique.

Pourquoi D est incorrecte : Traiter ESG comme un simple ajustement qualitatif post-valorisation reflète l'erreur consistant à considérer ces facteurs comme périphériques. Cette approche néglige la façon dont des risques ESG importants peuvent modifier directement les paramètres quantitatifs (croissance, marges, probabilité de défaut) et conduit à une modélisation financière incomplète pour un horizon de long terme.

Pourquoi B est incorrecte : S'appuyer principalement sur des notations ESG standardisées ignore la variabilité et le manque d'harmonisation entre fournisseurs de notations et la nécessité d'évaluer la matérialité par secteur et par émetteur. Les notations fournissent des indications utiles mais ne remplacent pas une analyse propriétaire qui identifie quels facteurs ESG sont réellement susceptibles d'affecter la performance financière d'une entreprise.

Pourquoi C est incorrecte : Une politique d'exclusion peut répondre à des préférences éthiques du client, mais reporter l'évaluation détaillée de l'impact financier de chaque exclusion crée un vide analytique. L'exclusion sans analyse de l'impact sur le risque/ rendement et sans considération de solutions de substitution peut augmenter le risque de concentration ou compromettre les objectifs de rendement du portefeuille.

---

## Question 6 (ID: q_0018)

Un conseiller prépare une recommandation pour un client qui souhaite aligner son portefeuille sur des critères ESG. Le client demande que le conseiller sélectionne les titres uniquement sur la base d'une note ESG fournie par un fournisseur réputé (p. ex. MSCI). Le conseiller n'a pas accès à la méthodologie détaillée du fournisseur ni à des recherches internes sur chaque émetteur. Quelle précaution essentielle doit-il prendre avant de fonder ses recommandations uniquement sur cette note ?

**A.** Adopter la note du fournisseur comme critère principal si elle est largement utilisée par le marché et s’appuyer sur le consensus des notations comme justification.
**B.** Vérifier la méthodologie spécifique du fournisseur et compléter par une diligence raisonnable interne, en expliquant au client les limites et les différences méthodologiques entre fournisseurs.
**C.** Filtrer les titres selon la note et la classification sectorielle du fournisseur, en supposant que la catégorisation sectorielle reflète toutes les exclusions et risques ESG pertinents.
**D.** Se fier principalement aux backtests et aux scores historiques publiés par le fournisseur et utiliser la notation comme critère de sélection principal si les résultats paraissent robustes.

**Correct Answer:** B

**Explanation:** STRUCTURE OBLIGATOIRE de l'explication (en français):

ÉTAPE 1 - Expliquer la bonne réponse:
B est correcte
- La réponse B est correcte parce qu'une note ESG est le produit d'une méthodologie (pondérations, sources de données, définitions des critères, traitement des données manquantes) qui varie significativement d'un fournisseur à l'autre. Vérifier la méthodologie permet au conseiller d'évaluer ce que la note mesure réellement, les hypothèses sous-jacentes et les limites (p. ex. couverture géographique, exclusions sectorielles, traitement des controverses). La diligence raisonnable interne (analyse complémentaire des émetteurs, vérification des exclusions, alignement avec les objectifs du client) est nécessaire pour s'assurer que la recommandation est convenable et documentée aux fins de la conformité et de la divulgation au client.

ÉTAPE 2 - Expliquer chaque distracteur:
Pourquoi A est incorrecte : Cette option confond popularité et validité méthodologique. Le fait qu'une note soit largement utilisée ou qu'il existe un « consensus » ne garantit pas que sa méthodologie correspond aux objectifs du client ni qu'elle couvre tous les risques ESG pertinents; des fournisseurs peuvent partager des biais ou des lacunes communes.

Pourquoi C est incorrecte : S'appuyer sur la classification sectorielle suppose à tort que celle-ci intègre toutes les exclusions ou risques ESG. Les classifications peuvent être incomplètes ou ne pas refléter des pratiques spécifiques d'une entreprise; de plus, une même société peut recevoir des scores très différents selon la méthodologie du fournisseur.

Pourquoi D est incorrecte : Les backtests et scores historiques renseignent sur le comportement passé, mais ils ne prouvent pas la solidité méthodologique ni l'adéquation au mandat du client. Les backtests sont sujets à biais (sélection, survivorship, surajustement) et ne remplacent pas l'analyse de la portée, des données et des hypothèses derrière la note.

---

## Question 7 (ID: q_0021)

Un client vous consulte au sujet d'une société cotée qui achète le café auprès de petits producteurs en Colombie. Récemment, des pluies extrêmes ont fortement réduit la récolte locale; la société n'a pas publié de mesures d'adaptation et on ignore l'ampleur de son exposition. Le client est un investisseur à long terme recherchant un revenu stable mais souhaite aussi intégrer des critères durables. Quelle est l'intervention la plus appropriée que vous, en tant que conseiller, devriez entreprendre en priorité ?

**A.** Demander au gestionnaire de portefeuille externe de décider des mesures opérationnelles sans en informer le client, en présumant que le gestionnaire réglera l'impact.
**B.** Suggérer de remplacer la société par une autre affichant des politiques ESG plus strictes pour respecter la préférence durable du client, sans analyse d'impact préalable.
**C.** Recommander de vendre immédiatement les positions dans la société et réallouer le capital vers des entreprises non exposées au café afin de supprimer le risque climatique.
**D.** Identifier le risque physique lié aux changements climatiques, évaluer sa matérialité (exposition, horizon, couvertures possibles), informer le client, puis recommander l'engagement actionnarial et un plan de contingence.

**Correct Answer:** D

**Explanation:** D est correcte

Pourquoi D est correcte : Cette option suit un raisonnement en plusieurs étapes requis pour un jugement professionnel : (1) reconnaître qu'il s'agit vraisemblablement d'un risque physique lié au climat; (2) mesurer la matérialité en évaluant l'exposition de la société (portion du revenu liée au café, horizon temporel, existence d'achats à terme ou assurances); (3) communiquer ces constats au client pour vérifier la convenance selon son horizon et ses besoins de revenu; et (4) recommander des actions proportionnées comme l'engagement actionnarial (exiger plans d'adaptation) et l'élaboration d'un plan de contingence (diversification graduelle, couverture, scénario de liquidité) avant de prendre des décisions irréversibles. Cette approche protège l'objectif de revenu stable du client tout en intégrant ses préférences ESG et en évitant une réaction hâtive.

Pourquoi C est incorrecte : Proposer une vente immédiate néglige l'étape d'évaluation de la matérialité et les préférences du client. Une liquidation précipitée peut compromettre le rendement et la diversification sans savoir si l'impact est durable ou déjà couvert par des mesures internes/contrats. C'est une réaction disproportionnée avant analyse et communication.

Pourquoi A est incorrecte : Déléguer la décision au gestionnaire sans informer le client omet la communication essentielle et la vérification de la convenance; cela suppose aussi que le gestionnaire a toutes les informations et la même tolérance au risque que le client. Une bonne pratique exige d'informer le client et d'exiger une analyse formelle avant action.

Pourquoi B est incorrecte : Remplacer immédiatement la société par une autre à politiques ESG plus strictes paraît conforme aux préférences durables, mais c'est prématuré sans analyse d'impact (effets sur le revenu, coûts de transaction, profil de risque). De plus, le remplacement automatique ignore la possibilité d'engagement actionnarial ou de mesures de mitigation moins coûteuses et plus appropriées au contexte du client.

---

## Question 8 (ID: q_0024)

Vous conseillez Lucie, exécutrice testamentaire, qui prévoit créer une fiducie testamentaire au profit de son conjoint afin de permettre le roulement fiscal au décès. Le projet de fiducie contient plusieurs clauses possibles. Laquelle des dispositions suivantes ferait perdre le statut de « fiducie au profit du conjoint » et entraînerait la perte du report d’impôt au décès ? (Informations incomplètes : la fiducie doit respecter l’exigence qu’au moment du décès le conjoint soit bénéficiaire principal du capital et ait droit au revenu pendant sa vie.)

**A.** Une clause autorisant expressément que, pendant sa vie, le conjoint puisse céder son droit aux revenus de la fiducie à un tiers, sans modification automatique du bénéficiaire du capital.
**B.** Une clause prévoyant que si le conjoint devient non‑résident fiscal, ses droits aux revenus seront suspendus mais que le capital restera détenu par la fiducie pour être versé au conjoint à son décès.
**C.** Une clause stipulant que le remariage du conjoint survivant déclenchera immédiatement la distribution d’une partie ou de la totalité du capital à une autre personne que le conjoint.
**D.** Une clause exigeant qu’à défaut d’une renonciation écrite du conjoint dans les 30 jours suivant le décès du constituant, le fiduciaire répartira le capital entre les enfants désignés (la renonciation permettrait au conjoint de conserver la part).

**Correct Answer:** C

**Explanation:** C est correcte

ÉTAPE 1 - Expliquer la bonne réponse:
- C est correcte : cette clause ferait perdre le statut de « fiducie au profit du conjoint » parce qu’elle crée une situation où, durant la vie du conjoint survivant, le capital peut être versé à une personne autre que le conjoint (le remariage déclenche une distribution de capital aux tiers). Pour qu’une fiducie soit admissible au roulement fiscal au décès, le conjoint doit être assuré d’être le bénéficiaire principal du capital au moment du décès et il ne doit pas exister de mécanisme qui permette au capital d’être transmis à des tiers pendant la vie du conjoint. Ici, la distribution automatique du capital au remariage constitue précisément une aliénation du capital avant le décès et empêche le traitement fiscal de roulement.

ÉTAPE 2 - Expliquer chaque distracteur :
Pourquoi A est incorrecte : la clause décrit une cession des droits aux revenus (droits de revenu), pas une capacité du conjoint à aliéner le capital. La caractéristique essentielle pour le roulement est que le conjoint soit bénéficiaire principal du capital au décès ; le fait de permettre la cession du revenu à un tiers ne change pas nécessairement le bénéficiaire du capital et, selon la rédaction, n’empêche pas le conjoint d’être le bénéficiaire du capital au décès. La confusion fréquente est de confondre droits de revenu et droits de capital.

Pourquoi B est incorrecte : la suspension temporaire des droits aux revenus en cas de non‑résidence fiscale peut poser des enjeux administratifs ou fiscaux, mais elle n’entraîne pas automatiquement la perte du statut si, au moment du décès, le conjoint demeure bénéficiaire du capital. Les règles de roulement portent sur l’entitlement au capital et au revenu au moment pertinent (et sur l’absence d’aliénation du capital à des tiers pendant la vie du conjoint) ; la non‑résidence seule ne suffit donc forcément pas à annuler le roulement.

Pourquoi D est incorrecte : cette clause conditionnelle (renonciation dans les 30 jours) est plausible comme mécanisme pratique, mais elle n’implique pas nécessairement que le capital soit destiné aux autres de façon automatique au moment du décès. Si, au moment du décès du constituant, la structure prévoit que le conjoint est le bénéficiaire principal du capital (le renoncement n’étant qu’une option après le décès), la fiducie peut encore satisfaire l’exigence de bénéficiaire principal du capital. La confusion courante est de penser que toute condition post‑décès annule le roulement; en réalité, c’est le fait que le capital puisse, de manière inévitable ou automatique, revenir à des tiers pendant la vie du conjoint qui cause la perte du statut, ce qui n’est pas nécessairement le cas ici selon la rédaction exacte.

Remarque pédagogique : l’élément déterminant pour le roulement fiscal est la garantie que le conjoint soit bénéficiaire du revenu pendant sa vie et bénéficiaire principal du capital au moment de son décès, sans mécanisme autorisant la transmission du capital à des tiers pendant la vie du conjoint. Les distracteurs reflètent des confusions courantes entre revenus vs capital, conditions post‑décès vs aliénation pendant la vie, et conséquences de la non‑résidence.

---

## Question 9 (ID: q_0026)

Vous conseillez Marie, qui envisage de transférer un portefeuille de 1,2 M$ à une fiducie pour procurer un revenu à son fils adulte (potentiellement admissible au crédit d'impôt pour personnes handicapées) et à ses deux autres enfants. Elle demande la meilleure stratégie fiscale depuis les changements de 2016. Compte tenu des règles fiscales actuelles sur les fiducies, quelle recommandation reflète le meilleur jugement professionnel ?

**A.** Favoriser une fiducie testamentaire qui pourra être traitée comme un 'graduated rate estate' (GRE) pour conserver l’accès aux taux progressifs pendant la période GRE (p. ex. jusqu’à 36 mois après le décès) et, si le fils est admissible, examiner la qualification comme 'qualified disability trust'; rappeler que les fiducies entre vifs sont généralement imposées au taux marginal le plus élevé sur les revenus non distribués.
**B.** Diviser les actifs maintenant en plusieurs petites fiducies entre vifs pour tenter d’obtenir plusieurs jeux de taux progressifs (chaque fiducie bénéficiant séparément des taux gradués) afin de réduire l’impôt global payé par la famille.
**C.** Préparer une fiducie testamentaire en supposant que les fiducies testamentaires conservent automatiquement l’accès aux taux progressifs indéfiniment après le décès, ce qui évitera la taxation au taux marginal le plus élevé applicable aux fiducies inter vivos.
**D.** Constituer immédiatement une fiducie entre vifs discrétionnaire : répartir le revenu aux bénéficiaires permettra d’imputer l’impôt à leur taux progressif, tandis que seuls les revenus conservés dans la fiducie seraient imposés au taux le plus élevé.

**Correct Answer:** A

**Explanation:** A est correcte

Pourquoi A est correcte : Cette option identifie les règles clés et propose un plan fondé sur elles. Depuis 2016, la plupart des fiducies (et en particulier les fiducies entre vifs) voient les revenus non distribués imposés au taux marginal le plus élevé; toutefois, une fiducie testamentaire peut, pendant la période suivant le décès, être traitée comme un graduated rate estate (GRE) et conserver l’accès aux taux progressifs pendant une période limitée (souvent jusqu’à environ 36 mois). De plus, une fiducie qui remplit les critères d’une qualified disability trust (pour un bénéficiaire admissible au crédit d’impôt pour personnes handicapées) peut aussi conserver des taux progressifs; ces deux mécanismes sont des exceptions utiles pour la planification fiscale, tandis que l’établissement d’une fiducie entre vifs n’offre généralement pas ces avantages pour les revenus non distribués.

Pourquoi D est incorrecte : Cette réponse présume qu’une fiducie entre vifs permet de répartir automatiquement le revenu et d’imputer l’impôt aux bénéficiaires à leurs taux progressifs. En réalité, bien que le revenu distribué en bonne et due forme soit imposable chez le bénéficiaire, les fiducies entre vifs sont généralement imposées au taux marginal le plus élevé sur les revenus non distribués et il existe des règles strictes sur le moment et la reconnaissance des distributions; l’idée qu’une simple création et répartition élimine l’impact du taux élevé est une application trop optimiste et incomplète de la règle.

Pourquoi C est incorrecte : Cette option reflète la confusion courante selon laquelle toutes les fiducies testamentaires conservent indéfiniment les taux gradués. En fait, seule la période où la succession est un GRE (période limitée après le décès) permet l’accès aux taux progressifs; ensuite la fiducie testamentaire devient normalement assujettie aux règles générales. Dire que l’accès est « automatique et indéfini » applique la règle au mauvais contexte et surestime l’avantage fiscal.

Pourquoi B est incorrecte : Proposer de fragmenter les actifs en plusieurs fiducies entre vifs pour multiplier les jeux de taux progressifs repose sur une stratégie d’évitement souvent neutralisée par les règles fiscales et les mesures anti‑évitement; de plus, les fiducies entre vifs restent en grande partie assujetties au taux marginal le plus élevé pour les revenus non distribués. Cette option applique partiellement le concept de diversification fiscale mais ignore les limites légales et pratiques (coûts, gouvernance, règles d’attribution) qui rendent la stratégie inapplicable ou inefficace.

---

## Question 10 (ID: q_0028)

Sonia, 48 ans, est atteinte d'une maladie débilitante progressive. Elle possède environ 220 000 $ en comptes non enregistrés et placements, reçoit actuellement des prestations provinciales d'invalidité modestes et souhaite (i) préserver son admissibilité à ces prestations, (ii) garantir un soutien financier flexible pour ses besoins non couverts et (iii) limiter l'impôt futur sur ses revenus de placement. En tant que conseiller, quelle solution fiduciaire conviendrait le mieux dès maintenant pour concilier ces priorités, en admettant que la situation nécessite un entretien juridique détaillé ultérieur ?

**A.** Une fiducie discrétionnaire inter vivos non spécifiquement établie pour protéger l'admissibilité aux prestations
**B.** Une fiducie familiale de protection d'actifs axée sur le fractionnement et le report fiscal
**C.** Une fiducie testamentaire simple créée au décès pour répartir l'héritage familial
**D.** Une fiducie pour personne handicapée (FAPH) inter vivos, rédigée pour préserver l'admissibilité aux prestations et conférer une discrétion au fiduciaire

**Correct Answer:** D

**Explanation:** D est correcte

Pourquoi D est correcte : Une fiducie pour personne handicapée (FAPH) inter vivos est conçue pour que le fiduciaire ait une discrétion absolue quant à l'utilisation du capital et du revenu au profit de la personne handicapée, de sorte que les actifs du trust ne sont pas réputés être la propriété directe du bénéficiaire. Cette structure permet de fournir un soutien complémentaire (soins, équipement, services) sans que les sommes du trust soient automatiquement comptées comme ressources aux fins des prestations provinciales d'invalidité, ce qui répond directement à la priorité de Sonia de préserver son admissibilité tout en garantissant un soutien flexible. De plus, la FAPH peut être combinée à d'autres outils (par ex. RDSP, planification fiscale) sous conseils spécialisés pour limiter l'impôt à long terme.

Pourquoi C est incorrecte : Une fiducie testamentaire simple ne prend effet qu'au décès et n'offre donc aucune protection des actifs de Sonia pendant sa vie; elle ne protège pas l'admissibilité aux prestations actuelles et n'aide pas à fournir immédiatement un soutien financier pour des besoins médicaux. Par conséquent, elle ne répond pas à la contrainte temporelle (protection dès maintenant) importante dans le cas de Sonia.

Pourquoi A est incorrecte : Une fiducie discrétionnaire inter vivos non spécifiquement conçue pour protéger l'admissibilité peut sembler proche d'une FAPH, mais sans les clauses particulières et le libellé légal adaptés, les règles provinciales peuvent considérer certains droits ou distributions comme des ressources du bénéficiaire, ce qui risquerait de compromettre les prestations. De plus, une fiducie générique peut soulever des questions fiscales ou d'attribution de revenu si elle n'est pas structurée pour le contexte des prestations pour personnes handicapées.

Pourquoi B est incorrecte : Une fiducie familiale de protection d'actifs vise principalement le fractionnement du revenu et le report fiscal au bénéfice d'une famille; elle n'est pas conçue pour préserver l'admissibilité aux programmes sociaux visant les personnes à faible revenu ou à besoins spéciaux. Les distributions d'une telle fiducie sont plus susceptibles d'être considérées comme des ressources personnelles et pourraient faire perdre des prestations provinciales, ce qui va à l'encontre d'une des priorités essentielles de Sonia.

Remarque pratique : Bien que la FAPH soit la solution la plus adaptée pour concilier la préservation des prestations et le soutien flexible, il faudra confirmer le type précis de prestations provinciales en cause, choisir un fiduciaire compétent et coordonner la FAPH avec d'autres outils (ex. RDSP, stratégies fiscales) en collaboration avec un avocat spécialisé et un fiscaliste afin d'optimiser à la fois la protection des prestations et les conséquences fiscales.

---

