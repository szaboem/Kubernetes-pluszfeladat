Kubernetes házi - LP8DIC
7.3 Hibatűrés - válaszok

Mi a Deployment szerepe?
A Deployment írja le, hogy milyen Podok fussanak (image, beállítások, replikaszám), és
hogyan legyenek frissítve. Nem közvetlenül kezeli a Podokat, hanem ReplicaSeteken
keresztül. Image-frissítésnél új ReplicaSetet hoz létre, és fokozatosan átteszi rá a
Podokat (rolling update). A régi ReplicaSet megmarad, így vissza lehet állni.

Mi a ReplicaSet szerepe?
A ReplicaSet figyeli, hogy mindig annyi Pod fusson, amennyi meg van adva. Ha kevesebb
van, indít újat, ha több, töröl. A backend frissítésekor két ReplicaSet volt: az 1.0-s
(0 Poddal) és a 2.0-s (2 Poddal).

Mi a Service szerepe?
A Service állandó IP-címet és DNS-nevet ad a Podoknak (nálunk: python-backend), és
szétosztja köztük a kéréseket. A Podok IP-címe minden újraindításnál változik, a
Service-é nem, ezért az nginx és a terhelésgenerátor is a Service nevét használja.

Miért nem romlik el az alkalmazás, ha törlünk egy Podot?
Mert a ReplicaSet észreveszi, hogy eggyel kevesebb Pod fut, és rögtön indít helyette
egy újat (nálam 5 másodperc alatt elindult). Amíg az új elindul, a Service a megmaradt
Podokra küldi a kéréseket. Az nginxből csak 1 replika van, ezért ott pár másodpercig
nem érhető el az oldal, amíg az új Pod el nem indul.

Mi történik a HPA replikaszámával, ha törlünk egy Python Podot?
Semmi, a HPA a Deployment kívánt replikaszámát állítja, a Pod törlése ezt nem
változtatja meg. A ReplicaSet ugyanannyira pótolja a Podokat. Nálam a HPA a törlés
előtt és után is 2 replikát mutatott.
