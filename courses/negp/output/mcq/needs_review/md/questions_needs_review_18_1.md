# Multiple Choice Questions
Total: 5
Generated: 2026-01-07T21:42:31.391556

---

## Question 1 (ID: q_0005)

Un conseiller aide un client qui souhaite ajouter une paire de titres à son portefeuille. Deux paires sont envisagées : la paire A et B a une corrélation de 0,90 entre elles; la paire C et D a une corrélation de 0,10. Les volatilités et les pondérations futures ne sont pas connues. En priorité, pour maximiser le bénéfice de diversification et réduire la variance du portefeuille existant, quelle paire le conseiller devrait-il privilégier ?

**A.** La paire C et D (corrélation 0,10), car une corrélation faible réduit la covariance entre les actifs et offre généralement un plus grand bénéfice de diversification.
**B.** La paire A et B (corrélation 0,90), car si leurs volatilités sont faibles la covariance restera négligeable et apportera un bénéfice de diversification.
**C.** La paire A et B si l'on peut surpondérer l'actif le moins volatil : une pondération appropriée peut compenser une corrélation élevée et réduire la variance.
**D.** La paire A et B si leurs bêtas diffèrent, puisque des bêtas différents réduiraient le risque systématique agrégé du portefeuille.

**Correct Answer:** A

**Explanation:** A est correcte

- Pourquoi A est correcte : La corrélation faible (0,10) entre C et D implique que le terme de covariance (2·w1·w2·σ1·σ2·ρ) dans la formule de la variance du portefeuille sera beaucoup plus faible que pour deux actifs fortement corrélés. Même si les volatilités σ1 et σ2 et les pondérations w1/w2 ne sont pas connues, une corrélation faible réduit mécaniquement la contribution conjointe des deux actifs à la variance totale, ce qui donne en général un meilleur bénéfice de diversification que des actifs fortement corrélés.

Pourquoi B est incorrecte : L'option suppose que de faibles volatilités annulent l'effet d'une corrélation élevée. En réalité, avec ρ = 0,90 la covariance restera proportionnelle à σ1·σ2 et pourra être significative ; on ne peut garantir un meilleur effet de diversification sans connaître effectivement σ et les pondérations. L'erreur courante ici est d'ignorer l'importance du terme de covariance en se focalisant seulement sur les volatilités.

Pourquoi D est incorrecte : Cette option confond bêta et corrélation entre deux actifs. Le bêta mesure la sensibilité d'un actif au marché (risque systématique), pas la corrélation bilatérale entre deux titres. Deux actifs peuvent avoir des bêtas différents tout en étant fortement corrélés entre eux; cela ne garantit donc pas un réel bénéfice de diversification entre ces deux titres.

Pourquoi C est incorrecte : Il est vrai que la pondération peut atténuer la contribution à la variance, mais surpondérer l'actif le moins volatil ne compense pas nécessairement une corrélation très élevée (ρ ≈ 0,90) : la covariance reste importante et limite le bénéfice de diversification. De plus, cette option présume que le conseiller maîtrise les volatilités et que des pondérations extrêmes sont acceptables, ce qui n'est pas avéré ici. L'erreur consiste à appliquer partiellement la règle (pondération) en surestimant sa capacité à annuler une forte corrélation.

---

## Question 2 (ID: q_0006)

Votre cliente, Mme Tremblay, a reçu 120 000 $ en héritage et souhaite une exposition « directe » au prix d'une marchandise (or, pétrole ou blé) pour un horizon de 6 à 12 mois. Elle privilégie une forte corrélation avec le prix au comptant, une bonne liquidité et veut limiter le risque de contrepartie. En tant que conseiller, quelles catégories de FNB offriront généralement la corrélation la plus forte avec le prix de la marchandise sous‑jacente, en tenant compte des compromis (coûts de stockage, roll yield, risque de contrepartie) ?

**A.** FNB synthétiques basés sur swaps répliquant l'indice à terme
**B.** FNB adossés à la marchandise physique et FNB basés sur contrats à terme sur la marchandise
**C.** FNB structurés autour d'options couvertes et d'indices agrégés de matières premières
**D.** FNB d'actions de sociétés extractrices et de services liés à la marchandise

**Correct Answer:** B

**Explanation:** B est correcte : Les FNB adossés physiquement détiennent la marchandise (ou l'équivalent proche) et suivent donc de très près le prix au comptant (ex. FNB or physique), tandis que les FNB basés sur contrats à terme détiennent ou exposent aux contrats à terme sur la marchandise, ce qui fournit une exposition directe au marché des matières premières. Ces deux catégories, malgré des compromis différents (coûts de stockage et frais pour les FNB physiques; risque de roll et effets de contango/backwardation pour les FNB à terme), offrent en général la corrélation la plus forte avec le prix sous‑jacent comparé aux autres structures d'ETF. Elles correspondent aussi mieux aux priorités de Mme Tremblay (liquidité et exposition directe), en permettant au conseiller d'expliquer les risques de roll yield et les coûts de détention.

Pourquoi A est incorrecte : Les FNB synthétiques basés sur swaps peuvent reproduire la performance d'un indice de matières premières, mais ils introduisent un risque de contrepartie lié au swap et peuvent présenter plus d'écarts de suivi si le swap n'est pas renouvelé ou si le fournisseur rencontre des problèmes. Ainsi, même s'ils sont « presque corrects » pour reproduire un indice, ils ne constituent pas la meilleure option lorsque le client veut minimiser le risque de contrepartie tout en obtenant une corrélation directe au prix au comptant.

Pourquoi D est incorrecte : Les FNB d'actions de sociétés extractrices reflètent la sensibilité des entreprises aux prix des matières premières, mais les cours des actions intègrent aussi des facteurs propres aux entreprises (levier opérationnel, gestion, conditions financières, fluctuations boursières). Cette exposition est indirecte et souvent moins corrélée au prix au comptant que des FNB physiques ou à terme — il s'agit d'une confusion courante entre exposition au secteur et exposition au prix spot.

Pourquoi C est incorrecte : Les FNB utilisant des options couvertes ou des indices agrégés peuvent réduire la volatilité ou offrir des profils de rendement particuliers, mais les stratégies d'options ajoutent des primes, de la décote temporelle et des profils asymétriques qui nuisent à la corrélation directe avec le prix spot. De plus, les indices agrégés diversifient entre plusieurs matières premières, ce qui diminue la corrélation avec le prix d'une marchandise spécifique que Mme Tremblay souhaite suivre.

---

## Question 3 (ID: q_0008)

Votre client, Mme Lépine, détient des parts d’un fonds commun dans un compte non enregistré. En décembre, le fonds distribue d’importants gains en capital que Mme Lépine doit déclarer, alors qu’elle n’a vendu aucune part. Vous n’avez pas l’historique de transactions du fonds (p. ex. rachats ou rotation). Quelle est l’explication la plus juste pour expliquer pourquoi un produit géré peut générer une imposition pour les porteurs sans qu’ils aient vendu, alors qu’un investisseur en titres individuels n’est imposé qu’à la cession?

**A.** Parce que certaines distributions de fonds incluent un retour de capital qui modifie le prix de base rajusté (ACB) des parts; cette confusion entre retour de capital et gains distribués explique pourquoi un porteur peut croire être imposé sans vente.
**B.** Parce que le fonds lui‑même réalise et déclenche fiscalement des gains lorsqu’il vend des titres (pour rebalancer, gérer des rachats ou réaliser des profits) et répartit ces gains aux porteurs; ces distributions de gains sont imposables pour les porteurs l’année de réalisation, alors que pour un titre individuel l’imposition survient au moment où l’investisseur le vend.
**C.** Parce que le gestionnaire peut requalifier les plus‑values latentes en distributions catégorisées différemment (p. ex. dividendes admissibles) et ainsi créer une imposition immédiate pour les porteurs, ce qui n’est pas possible avec un titre détenu individuellement.
**D.** Parce que les distributions diminuent la valeur liquidative et le prix de rachat des parts, ce qui provoque automatiquement un ajustement fiscal pour chaque porteur même si celui‑ci n’a pas cédé ses parts.

**Correct Answer:** B

**Explanation:** B est correcte

- Pourquoi B est correcte : Un fonds commun (souvent une fiducie) réalise des opérations sur son portefeuille — ventes liées au rebalancement, à la couverture de rachats ou à la prise de profits — et ces cessions génèrent des gains réalisés au niveau du fonds. Fiscalement, ces gains réalisés sont distribués aux porteurs et doivent être déclarés par eux l’année de réalisation, même si le porteur n’a pas vendu ses parts. À l’inverse, pour un titre détenu individuellement, le gain n’est réalisé (et imposable) que lorsque l’investisseur cède ce titre. Ainsi, la différence tient au fait que le véhicule collectif réalise et impute fiscalement des gains au niveau du fonds, puis les répercute aux investisseurs.

Pourquoi A est incorrecte : A confond deux notions distinctes. Le « retour de capital » (ROC) réduit effectivement le prix de base rajusté (ACB) et n’est généralement pas imposable au moment du versement — il diminue l’ACB jusqu’à une cession éventuelle. En revanche, une distribution de gains en capital est un revenu imposable pour le porteur; ce n’est pas le ROC qui explique l’imposition immédiate des gains distribués.

Pourquoi D est incorrecte : D décrit l’effet mécanique d’une distribution sur la valeur liquidative (NAV) mais attribue à tort l’imposition à un « ajustement fiscal automatique » lié uniquement à la baisse de NAV. En réalité, l’imposition provient de la nature de la distribution (gain réalisé distribué) et non d’un simple ajustement de prix; la baisse du NAV reflète la distribution mais n’est pas en elle‑même la cause fiscale.

Pourquoi C est incorrecte : C suppose que le gestionnaire peut requalifier arbitrairement la nature fiscale des revenus (transformer plus‑values latentes en dividendes admissibles) pour imposer différemment les porteurs. Ce n’est pas ainsi que la fiscalité fonctionne : la caractérisation des revenus distribués dépend de la nature des revenus réalisés par le fonds et des règles fiscales applicables, et un gestionnaire ne peut pas simplement requalifier des gains en dividendes pour en changer la date d’imposition.

---

## Question 4 (ID: q_0029)

Un client vous demande d'évaluer le risque d'un lot de placements qu'il envisage. Il souhaite répartir 120 000 $ également entre deux titres non corrélés a priori, mais une étude hypothétique suppose une corrélation parfaite de −1 entre eux. Les écarts‑types attendus sont 10 % pour l'actif A et 15 % pour l'actif B, et les pondérations sont de 50 %‑50 %. En tant que conseiller, quel écart‑type devriez‑vous indiquer comme résultat numérique attendu du portefeuille (en supposant que la corrélation est effectivement −1) ?

**A.** 12,75 % — racine de la moyenne des variances (erreur de traitement des covariances)
**B.** 2,50 % — |0,5×10 % − 0,5×15 %| (corrélation −1 réduit la variance cross‑term)
**C.** 12,50 % — moyenne arithmétique des écarts‑types (ignore la variance et la corrélation)
**D.** 5,00 % — différence absolue des écarts‑types sans tenir compte des pondérations

**Correct Answer:** B

**Explanation:** B est correcte

Pourquoi A est incorrecte : L'option A applique la "racine de la moyenne des variances" (√[(σ1²+σ2²)/2]), ce qui ignore le terme de covariance et suppose implicitement une agrégation inappropriée des risques. Cette méthode n'est pas la formule de la variance d'un portefeuille à deux actifs et conduit à une surestimation ici.

Pourquoi C est incorrecte : L'option C prend la moyenne arithmétique des écarts‑types (0,5×10 % + 0,5×15 % = 12,5 %). C'est une erreur fréquente qui traite l'écart‑type comme une grandeur additive; elle néglige la relation entre variances, covariances et pondérations, et donc ne tient pas compte de la corrélation −1 qui peut réduire fortement le risque du portefeuille.

Pourquoi D est incorrecte : L'option D utilise la différence absolue des écarts‑types sans pondération (|10 % − 15 %| = 5,0 %). Cette approche oublie que les pondérations affectent l'écart‑type du portefeuille; la formule correcte, lorsque ρ = −1, est |w1σ1 − w2σ2|, et non la simple différence non pondérée des σ.

Explication détaillée de la bonne réponse : Lorsque la corrélation ρ entre deux actifs vaut −1, la variance du portefeuille se simplifie à (w1σ1 − w2σ2)². Avec w1 = w2 = 0,5, σ1 = 10 % et σ2 = 15 %, on obtient |0,5×0,10 − 0,5×0,15| = |0,05 − 0,075| = 0,025 soit 2,50 %. Remarque professionnelle : bien que le calcul donne 2,50 % si ρ = −1, une corrélation parfaitement négative est rare et peut ne pas être stable dans le temps; en pratique, le conseiller doit avertir le client de ce caractère hypothétique et vérifier la robustesse de la stratégie face à des corrélations différentes.

---

## Question 5 (ID: q_0030)

Michel envisage un gel successoral sur sa société de portefeuille afin de transférer la croissance future à ses enfants. Le gel est mis en place avant son décès et Michel conserve des actions à valeur figée (actions privilégiées à valeur fixe). Quel montant sera inclus dans l'actif imposable de sa succession au moment du décès, en l'absence d'autres opérations intervenues entre‑temps?

**A.** Seule la valeur figée au moment du gel — c.-à-d. la valeur des actions conservées par Michel — est incluse dans l'actif imposable de sa succession; la plus‑value antérieure a été traitée au moment du gel et la croissance ultérieure revient aux nouveaux titulaires.
**B.** Aucune valeur n'est incluse dans la succession liée au gel, puisque le transfert de la croissance future a transféré l'ensemble de la valeur économique aux nouveaux titulaires et ôte toute assiette imposable au décès.
**C.** La totalité de la valeur des actions au moment du décès, y compris la croissance survenue après le gel, sera incluse dans la succession, puisque la valeur finale est déterminée à la date du décès.
**D.** Seule la plus‑value accumulée jusqu'à la date du gel sera imposée dans la succession, car elle représente la valeur réalisée avant le transfert et doit être réglée à la clôture de la succession.

**Correct Answer:** A

**Explanation:** A est correcte
- Pourquoi A est correcte : Dans un gel successoral classique, le propriétaire fige la valeur des actions qu'il conserve (souvent sous forme d'actions privilégiées à valeur fixe) et les nouveaux détenteurs reçoivent les actions de croissance. La valeur qui figure dans la succession au décès correspond donc à la valeur figée des actions encore détenues par Michel. De plus, la plus‑value accumulée jusqu'au moment du gel est généralement réputée réalisée (ou traitée fiscalement) au moment du gel — elle n'est pas réimposée en tant que « nouvelle » plus‑value dans la succession sur la croissance post‑gel, puisque cette croissance appartient aux nouveaux titulaires.

Pourquoi C est incorrecte : C suppose que toute la valeur marchande au décès, y compris la croissance post‑gel, revient à la succession. Cela confond la valeur juridique/économique au décès avec la structure du gel : le transfert de la croissance fait en sorte que la hausse après le gel appartient aux nouveaux titulaires, de sorte que la succession n'inclut pas cette croissance pour les actions que Michel a gelées.

Pourquoi D est incorrecte : D affirme que la plus‑value accumulée jusqu'au gel sera imposée dans la succession. En réalité, la plus‑value antérieure est traitée au moment du gel (ou fait l'objet d'un mécanisme fiscal prévu lors du gel); elle n'est normalement pas « imposée dans la succession » au décès, car l'événement imposable lié à cette plus‑value s'est déjà produit au gel.

Pourquoi B est incorrecte : D soutient qu'aucune valeur n'est incluse dans la succession du fait du gel, ce qui est inexact. Même si la croissance future est transférée, le constituant conserve généralement des actions à valeur figée dont la valeur figure dans son actif au décès; la succession inclut donc cette valeur figée, et il peut y avoir des conséquences fiscales liées aux actions détenues au moment du décès.

---

