# LP8DICHW Helm chart

A chart telepíti a teljes alkalmazást: a Python backendet (Deployment, Service, HPA), az nginx frontendet (Deployment, NodePort Service, ConfigMap) és a terhelésgenerátort (Deployment, ConfigMap).

## Használat

```bash
./deploy.sh                                              # telepítés vagy frissítés
helm lint ./helm/webapp
helm template webapp ./helm/webapp --namespace lp8dic
helm list -n lp8dic
helm status webapp -n lp8dic
helm get values webapp -n lp8dic
helm uninstall webapp -n lp8dic
```

## Beállítások (values.yaml)

- `python`: image (`szaboem/python-homework:1.0`), replikák (2), Service port (5713), CPU/memória request és limit
- `hpa`: min. 2, max. 5 replika, 50% CPU cél, leskálázási várakozás (60 s)
- `nginx`: image (`nginx:1.27`), replikák (1), NodePort (31713), CPU/memória request és limit
- `loadGenerator`: replikák (1), CPU/memória request és limit, `requestInterval` (1), `computeDuration` (5), `concurrentRequests` (3)

Az nginx konfigurációja és a HTML oldal a `files/` mappában van. Ha egy ConfigMap tartalma változik, a `helm upgrade` újraindítja a hozzá tartozó Podokat (`checksum/config` annotáció).
