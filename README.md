# Kubernetes házi - kétrétegű webalkalmazás (Nginx, Python, HPA, Helm)

Szabó Emma Boglárka (LP8DIC)

Az alkalmazás egy Nginx frontendből, egy Python (Flask) backendből és egy Python terhelésgenerátorból áll. A backendet egy HPA skálázza 2 és 5 replika között a CPU-használat alapján. Először sima YAML fájlokkal telepítettem, utána Helm charttal (`LP8DICHW`), amit a `deploy.sh` telepít.

Mindent a tárgy klaszterén futtattam (jump szerver: 130.127.132.222, 1 master + 4 node, Kubernetes v1.30.14). Minden erőforrás az `lp8dic` névtérben van. A feladat néhány helyen `webapp` névteret ír, de mivel minden a Neptun-kódos névtérbe kell, ott is az `lp8dic`-et használtam. A Helm release neve `webapp`.

```
kubernetes-homework/
├── python-app/      app.py, Dockerfile, requirements.txt
├── nginx/           index.html, nginx.conf
├── k8s/             YAML manifestek (Helm előtti telepítés)
│   └── experiments/ ConfigMapok a terheléses kísérletekhez (low, medium, high)
├── helm/webapp/     Helm chart
├── deploy.sh
├── README.md
└── README.txt       válaszok a 7.3-as kérdésekre
```

## 1. Az alkalmazás áttekintése

- **Nginx frontend:** kiszolgál egy HTML oldalt, és a `/api/...` és `/health` kéréseket továbbítja a backendnek. 1 replika, NodePort Service (port: 31713), a konfiguráció és a HTML egy ConfigMapban (`nginx-config`) van. Image: `nginx:1.27`.
- **Python backend:** Flask alkalmazás, gunicornnal fut az 5000-es porton. Kezdetben 2 replika, ClusterIP Service (`python-backend`, port: 5713). Image: `szaboem/python-homework:1.0`.
- **Terhelésgenerátor:** ugyanaz az image, mint a backend, csak `APP_MODE=load-generator` beállítással. A `/api/compute` végpontot hívja, a beállításai a `load-generator-config` ConfigMapban vannak.

A backend végpontjai:
- `/api/message`: egy egyszerű JSON üzenet;
- `/api/info`: a Pod neve (hostname) és a verzió;
- `/api/compute?seconds=N`: N másodpercig prímszámokat számol (alapból 5 s, legfeljebb 15 s);
- `/health`: 200-at ad vissza, ezt használják a próbák.

A RandomPort-1 nálam 5713, a RandomPort-2 31713.

## 2. Architektúra

```
                  NodePort 31713
böngésző / curl ----------------> nginx-frontend (1 pod) <---- nginx-config (ConfigMap)
                                        |
                                        | python-backend:5713
                                        v
python-load-generator ----------> python-backend Service (ClusterIP, 5713 -> 5000)
        ^                               |
        |                               v
load-generator-config           python-backend podok (2-5 db) <---- python-hpa
     (ConfigMap)
```

Kívülről csak az nginx érhető el. A klaszter node-jai belső hálózaton vannak, ezért a teszteket a jump szerverről csináltam (`http://10.254.0.88:31713`). Az nginx és a terhelésgenerátor is a Service nevén keresztül éri el a backendet, Pod IP-t sehol nem használnak.

## 3. Docker image készítése

Egy image van két módban, a módot az `APP_MODE` környezeti változó választja ki: `server` (ez az alapértelmezett) vagy `load-generator`.

```dockerfile
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_MODE=server

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py .

EXPOSE 5000
# APP_MODE=server (default) or APP_MODE=load-generator
CMD ["python", "app.py"]
```

```bash
docker build -t szaboem/python-homework:1.0 python-app
docker push szaboem/python-homework:1.0
```

A 2.0-s verzióhoz az `app.py`-ban átírtam a verziót és az üzenetet, majd ugyanígy megépítettem és feltöltöttem `szaboem/python-homework:2.0` néven:

```python
VERSION = "2.0"
MESSAGE = "Hello from Python 2.0! (rolling update)"
```

```text
$ docker image ls szaboem/python-homework
IMAGE                         ID             DISK USAGE   CONTENT SIZE
szaboem/python-homework:1.0   e40c70283149        205MB         49.9MB
szaboem/python-homework:2.0   940900bde344        205MB         49.9MB
```

## 4. Telepítés Kubernetes manifestekkel

```bash
kubectl create namespace lp8dic
kubectl apply -f k8s/python-deployment.yaml -f k8s/python-service.yaml
kubectl apply -f k8s/nginx-configmap.yaml -f k8s/nginx-deployment.yaml -f k8s/nginx-service.yaml
kubectl apply -f k8s/python-hpa.yaml
kubectl apply -f k8s/load-generator-configmap.yaml -f k8s/load-generator-deployment.yaml
```

Pár dolog a manifestekről:
- A backendnek van readiness és liveness próbája a `/health`-re, és egy 5 másodperces `preStop` várakozása, hogy frissítéskor a leálló Pod még befejezze a kéréseit.
- Az nginx konfigurációja és a HTML oldal a ConfigMapból van felcsatolva, így ezek módosításához nem kell új image.
- Az nginx `resolver` beállítással oldja fel a backend nevét, mert egy korábbi próbálkozásnál a Helm újratelepítése után a Service új IP-t kapott, és az nginx még a régire küldte a kéréseket.

```text
$ kubectl get all -n lp8dic -o wide
NAME                                  READY   STATUS    RESTARTS   AGE   IP             NODE
pod/nginx-frontend-879f8df46-7ncjs    1/1     Running   0          10s   10.244.2.103   node-2
pod/python-backend-5bfc58f99c-8r6gp   1/1     Running   0          12s   10.244.3.142   node-3
pod/python-backend-5bfc58f99c-mftzb   1/1     Running   0          12s   10.244.1.129   node-1

NAME                     TYPE        CLUSTER-IP       EXTERNAL-IP   PORT(S)        AGE
service/nginx-frontend   NodePort    10.103.219.231   <none>        80:31713/TCP   10s
service/python-backend   ClusterIP   10.101.67.171    <none>        5713/TCP       12s
```

### Tesztek

```text
$ curl -s http://10.254.0.88:31713/ | head -n 25
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Kubernetes homework - LP8DIC</title>
...

$ curl -s http://10.254.0.88:31713/api/message
{"application":"Kubernetes homework","message":"Hello from Python!"}

$ for i in $(seq 1 8); do curl -s http://10.254.0.88:31713/api/info; echo; done
{"hostname":"python-backend-5bfc58f99c-8r6gp","version":"1.0"}
{"hostname":"python-backend-5bfc58f99c-mftzb","version":"1.0"}
{"hostname":"python-backend-5bfc58f99c-8r6gp","version":"1.0"}
{"hostname":"python-backend-5bfc58f99c-mftzb","version":"1.0"}
...

$ curl -s 'http://10.254.0.88:31713/api/compute?seconds=3'
{"calculation":"prime numbers","execution_time":3.0,"hostname":"python-backend-5bfc58f99c-mftzb","result":40252}

$ curl -s -o /dev/null -w 'GET /health -> HTTP %{http_code}\n' http://10.254.0.88:31713/health
GET /health -> HTTP 200
```

Az `/api/info` két különböző hostnevet ad vissza, tehát a Service mindkét backend Pod között osztja a kéréseket.

### Frissítések

**HTML oldal módosítása:** az `index.html`-ben a "Frontend v1" szöveget "Frontend v2 (updated ConfigMap)"-ra írtam, frissítettem a ConfigMapot, és újraindítottam az nginxet:

```text
$ kubectl apply -f /tmp/nginx-configmap-v2-lp8dic.yaml
configmap/nginx-config configured
$ kubectl rollout restart deployment/nginx-frontend -n lp8dic
deployment.apps/nginx-frontend restarted
$ kubectl rollout status deployment/nginx-frontend -n lp8dic --timeout=120s
deployment "nginx-frontend" successfully rolled out
$ curl -s http://10.254.0.88:31713/ | grep -o 'Frontend v[0-9][^<]*'
Frontend v2 (updated ConfigMap)
```

**Backend frissítése 1.0-ról 2.0-ra (rolling update):**

```text
$ kubectl set image deployment/python-backend python-backend=szaboem/python-homework:2.0 -n lp8dic
deployment.apps/python-backend image updated
$ kubectl rollout status deployment/python-backend -n lp8dic --timeout=240s
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 old replicas are pending termination...
deployment "python-backend" successfully rolled out

$ kubectl get rs -n lp8dic -l app=python-backend
NAME                        DESIRED   CURRENT   READY   AGE
python-backend-5bfc58f99c   0         0         0       12m
python-backend-86ff4b798    2         2         2       42s

$ curl -s http://10.254.0.88:31713/api/message
{"application":"Kubernetes homework","message":"Hello from Python 2.0! (rolling update)"}
```

A frissítés alatt fél másodpercenként hívtam az `/api/message`-et: 80 kérésből 79 sikerült, csak egy nem kapott választ a legelején. A régi ReplicaSet 0 Poddal megmarad, arra vissza lehetne állni. A terhelésgenerátort is átállítottam 2.0-ra, mert ugyanazt az image-et használja.

A terhelésgenerátor ConfigMapjának módosítását az 5. pont mutatja.

## 5. Terhelésgenerálás

A terhelésgenerátor a beállításait környezeti változókból olvassa (`envFrom` a `load-generator-config` ConfigMapból). Minden körben `CONCURRENT_REQUESTS` darab párhuzamos kérést küld a `BACKEND_URL/api/compute?seconds=COMPUTE_DURATION` címre (`ThreadPoolExecutor`-ral), kiírja az eredményt, majd vár `REQUEST_INTERVAL` másodpercet.

Kezdő értékek (`k8s/load-generator-configmap.yaml`):

```yaml
BACKEND_URL: "http://python-backend:5713"
REQUEST_INTERVAL: "1"
COMPUTE_DURATION: "5"
CONCURRENT_REQUESTS: "3"
```

A környezeti változókat a konténer csak induláskor olvassa be, ezért ConfigMap-módosítás után újra kell indítani:

```bash
kubectl apply -f k8s/experiments/load-high.yaml
kubectl rollout restart deployment/python-load-generator -n lp8dic
```

Három kísérletet csináltam:

| Kísérlet | INTERVAL / DURATION / CONCURRENT | HPA szerinti CPU | Replikák |
| --- | --- | --- | --- |
| alacsony | 20 / 1 / 1 | 1-22% | 2 |
| közepes | 20 / 1 / 2 | 2-40% | 2 |
| magas | 1 / 10 / 10 | 293-456% | 5 |

Magas terhelésnél ellenőriztem, hogy a Pod tényleg az új értékeket kapta meg:

```text
$ kubectl exec deploy/python-load-generator -n lp8dic -- env | grep -E 'APP_MODE|BACKEND_URL|REQUEST_INTERVAL|COMPUTE_DURATION|CONCURRENT_REQUESTS' | sort
APP_MODE=load-generator
BACKEND_URL=http://python-backend:5713
COMPUTE_DURATION=10
CONCURRENT_REQUESTS=10
REQUEST_INTERVAL=1
$ kubectl logs deploy/python-load-generator -n lp8dic --tail=6
...
[load-generator] batch=11 ok=10/10 took=10.3s hosts={...}
```

## 6. Erőforrás-kezelés

| Komponens | CPU request | CPU limit | Memória request | Memória limit |
| --- | --- | --- | --- | --- |
| Python backend | 100m | 500m | 128Mi | 256Mi |
| Nginx frontend | 50m | 250m | 64Mi | 128Mi |
| Terhelésgenerátor | 50m | 200m | 64Mi | 128Mi |

Magas terhelésnél:

```text
$ kubectl top pods -n lp8dic
NAME                                    CPU(cores)   MEMORY(bytes)
nginx-frontend-879f8df46-7ncjs          1m           4Mi
python-backend-5bfc58f99c-g99nr         280m         30Mi
python-backend-5bfc58f99c-qz6zj         243m         30Mi
python-backend-5bfc58f99c-rhwd5         454m         30Mi
python-backend-5bfc58f99c-rk4x6         452m         30Mi
python-backend-5bfc58f99c-xtvdw         460m         30Mi
python-load-generator-dbdf89f69-5v549   4m           26Mi
```

**1. CPU request és limit különbsége:** a request az a CPU-mennyiség, amit a konténer biztosan megkap, ez alapján osztja el a scheduler a Podokat a node-ok között. A limit a maximum, ennél többet nem használhat.

**2. Ha egy konténer több CPU-t használna a limitnél:** nem áll le, csak lelassul (throttling). Ez a mérésen is látszik: a backend Podok 500m körül megálltak.

**3. Ha egy konténer túllépi a memórialimitet:** leállítja a rendszer (OOMKilled), és újraindul.

**4. Miért fontos a CPU request a HPA-nak:** a HPA a kihasználtságot a requesthez képest számolja. Nálunk 100m a request, így az 50%-os cél 50m-et jelent Podonként. Request nélkül nem tudná kiszámolni.

**5. Melyik komponens használja a legtöbb CPU-t:** a Python backend, mert az számol. A terhelésgenerátor csak vár a válaszokra (4m), az nginxen pedig nem megy át ez a forgalom (1m).

## 7. HPA

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: python-hpa
  namespace: lp8dic
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: python-backend
  minReplicas: 2
  maxReplicas: 5
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 50
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 60
```

A HPA az átlagos CPU-kihasználtság alapján számolja a replikaszámot (kívánt = jelenlegi * kihasználtság / cél), 2 és 5 között. A leskálázás alapból 5 perc várakozás után történik, ezt 60 másodpercre vettem le, hogy ne kelljen sokat várni.

A kísérletek alatt 20 másodpercenként lekérdeztem a HPA állapotát (`kubectl get hpa`, `kubectl top pods`), ezekből van egy-egy részlet.

**A - alacsony terhelés:** a backend 2 replikán maradt. A legelején egy rövid ideig 4 replikára ment, mert közvetlenül előtte futtattam a 3 másodperces `/api/compute` tesztet, de utána visszaállt 2-re.

```text
09:57:09  CPU: 1%   replicas: 2
09:57:29  CPU: 15%  replicas: 2
09:59:05  CPU: 40%  replicas: 2   (közepes terhelés)
```

**B - magas terhelés:** 42 másodperc alatt felment 5 replikára, és ott maradt:

```text
10:01:01  CPU: 35%   replicas: 2
10:01:22  CPU: 293%  replicas: 2 (desired: 5)
10:01:43  CPU: 456%  replicas: 5
10:03:06  CPU: 377%  replicas: 5

$ kubectl describe hpa python-hpa -n lp8dic
...
  ScalingLimited  True    TooManyReplicas   the desired replica count is more than the maximum replica count
```

**C - terhelés visszaállítása alacsonyra:** kb. 2 perc alatt visszament 2 replikára:

```text
10:03:20  CPU: 377%  replicas: 5
10:04:23  CPU: 10%   replicas: 5
10:05:04  CPU: 5%    replicas: 5
10:05:25  CPU: 15%   replicas: 2

$ kubectl describe hpa python-hpa -n lp8dic
...
Events:
  ...
  Normal   SuccessfulRescale   4m26s   New size: 5; reason: cpu resource utilization (percentage of request) above target
  Normal   SuccessfulRescale   40s     New size: 2; reason: All metrics below target
```

## 8. Hibatűrés

**Python Pod törlése:** a Kubernetes rögtön indított helyette egy újat, ami 5 másodperc alatt elindult. Közben a másik Pod kiszolgálta a kéréseket, a HPA replikaszáma 2 maradt.

```text
$ kubectl delete pod python-backend-5bfc58f99c-g99nr -n lp8dic --wait=false
pod "python-backend-5bfc58f99c-g99nr" deleted
$ kubectl get pods -n lp8dic -l app=python-backend -w
NAME                              READY   STATUS              RESTARTS   AGE
python-backend-5bfc58f99c-2vzgg   0/1     Pending             0          0s
python-backend-5bfc58f99c-g99nr   1/1     Terminating         0          10m
python-backend-5bfc58f99c-rhwd5   1/1     Running             0          10m
python-backend-5bfc58f99c-2vzgg   0/1     ContainerCreating   0          0s
python-backend-5bfc58f99c-2vzgg   1/1     Running             0          5s
```

**Nginx Pod törlése:** az új nginx Pod 5 másodperc alatt elindult, utána az oldal újra elérhető volt:

```text
$ kubectl delete pod nginx-frontend-879f8df46-7ncjs -n lp8dic --wait=false
pod "nginx-frontend-879f8df46-7ncjs" deleted
$ kubectl get pods -n lp8dic -l app=nginx-frontend -w
NAME                             READY   STATUS              RESTARTS   AGE
nginx-frontend-879f8df46-7ncjs   1/1     Terminating         0          11m
nginx-frontend-879f8df46-bhsjg   0/1     ContainerCreating   0          1s
nginx-frontend-879f8df46-bhsjg   1/1     Running             0          5s
$ curl -s -o /dev/null -w 'GET / -> HTTP %{http_code}\n' http://10.254.0.88:31713/
GET / -> HTTP 200
```

A kérdésekre a válaszok a `README.txt`-ben vannak.

## 9. Helm

A chart a `helm/webapp` mappában van (neve: `LP8DICHW`), és mind a 8 erőforrást tartalmazza. Minden beállítás a `values.yaml`-ban van (image, replikák, erőforrások, HPA, portok, terhelésgenerátor). A névteret a `--create-namespace` hozza létre.

A `deploy.sh` megnézi, hogy telepítve van-e a Helm, és ha még nincs release, telepít, ha van, frissít, a végén pedig kiírja az állapotot:

```bash
./deploy.sh
```

**A, B - lint és template:**

```text
$ helm lint ./helm/webapp
==> Linting ./helm/webapp
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed

$ helm template webapp ./helm/webapp --namespace lp8dic
...
```

**C - telepítés:**

```text
$ ./deploy.sh
Helm: v3.16.4+g7877b45
Release 'webapp' not found in namespace 'lp8dic' -> helm install
NAME: webapp
NAMESPACE: lp8dic
STATUS: deployed
REVISION: 1

$ kubectl get all,hpa,configmap -n lp8dic
NAME                                        READY   STATUS    RESTARTS   AGE
nginx-frontend-594ffd59d5-jjqrl         1/1     Running   0          8s
python-backend-5bfc58f99c-527pm         1/1     Running   0          8s
python-backend-5bfc58f99c-8ldl2         1/1     Running   0          8s
python-load-generator-f66c9f7bc-5n7nt   1/1     Running   0          8s
...
```

**D - a release adatai:**

```text
$ helm list -n lp8dic
NAME    NAMESPACE  REVISION  UPDATED                                  STATUS    CHART           APP VERSION
webapp  lp8dic     1         2026-12-09 10:08:05.708678012 +0000 UTC  deployed  LP8DICHW-0.1.0  1.0

$ helm get values webapp -n lp8dic --all
...
loadGenerator:
  config:
    computeDuration: 5
    concurrentRequests: 3
    requestInterval: 1
...
```

**E - frissítés:** a `values.yaml`-ban a `requestInterval`-t 1-ről 3-ra írtam, majd újra lefuttattam a `deploy.sh`-t:

```text
$ ./deploy.sh
Release 'webapp' exists in namespace 'lp8dic' -> helm upgrade
Release "webapp" has been upgraded. Happy Helming!
REVISION: 2

$ kubectl exec deploy/python-load-generator -n lp8dic -- env | grep -E 'APP_MODE|BACKEND_URL|REQUEST_INTERVAL|COMPUTE_DURATION|CONCURRENT_REQUESTS' | sort
APP_MODE=load-generator
BACKEND_URL=http://python-backend:5713
COMPUTE_DURATION=5
CONCURRENT_REQUESTS=3
REQUEST_INTERVAL=3
```

A deploymentben van egy `checksum/config` annotáció, ezért ha a ConfigMap változik, a Helm magától újraindítja a Podot.

**F - eltávolítás:**

```text
$ helm uninstall webapp -n lp8dic --wait
release "webapp" uninstalled
$ kubectl get namespace lp8dic
NAME     STATUS   AGE
lp8dic   Active   46s
```

A `helm uninstall` törli a release összes erőforrását (Deploymentek, Service-ek, ConfigMapok, HPA, Podok). A névtér megmarad, mert azt nem a chart hozta létre, hanem a `--create-namespace`. Utána a `deploy.sh`-val újra fel lehetett telepíteni.

## 10. Teszteredmények

| # | Teszt | Eredmény |
| --- | --- | --- |
| 1 | Frontend elérése | megjön a HTML oldal |
| 2 | `/api/message` | JSON válasz a backendtől |
| 3 | `/api/info` többször | két különböző hostname |
| 4 | `/api/compute` | 3 s számítás, `result: 40252` |
| 5 | Backend replikák | 2 Pod fut |
| 6 | Erőforrás-használat | `kubectl top` működik |
| 7 | Terhelés növelése | a backend CPU-ja nő |
| 8 | HPA felskálázás | 2 -> 5 replika, nem megy 5 fölé |
| 9 | Terhelés csökkentése | visszamegy 2 replikára |
| 10 | Python Pod törlése | új Pod indul helyette |
| 11 | Nginx Pod törlése | új Pod indul helyette |
| 12 | ConfigMap módosítása | az új HTML és az új terhelési beállítások érvényesek |
| 13 | Image frissítése | rolling update 1.0 -> 2.0 |
| 14 | Telepítés Helmmel | minden erőforrás létrejön |
| 15 | Frissítés Helmmel | `REQUEST_INTERVAL=3` a Podban |
| 16 | Eltávolítás Helmmel | a release törlődik, a névtér marad |

A tesztekről képernyőképek helyett a terminálkimeneteket tettem be.
