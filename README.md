# Moonin Platform Helm Chart

> A Helm chart for deploying Moonin Platform on Kubernetes.

Chart version: 0.1.55

## Prerequisites

- Kubernetes 1.25 or later.
- Helm 3.15 or later.
- An image pull secret named `ghcr-secret` in the target namespace when private
  Moonin images are used.
- The application secrets referenced by `values.yaml`, including
  `moonin-license`, `db-secret`, and `moonin-front-secret`.

## Install from GHCR

```sh
helm upgrade --install moonin-platform oci://ghcr.io/moonin-lab/moonin-platform --version 0.1.55 --namespace arguz --create-namespace
```

## Install from GitHub Pages

```sh
helm repo add moonin-platform https://moonin-lab.github.io/Moonin-Platform-Chart
helm repo update
helm upgrade --install moonin-platform moonin-platform/moonin-platform --namespace arguz --create-namespace
```

## Configuration

The chart's defaults are in [`values.yaml`](values.yaml). Provide environment-
specific overrides in a separate values file:

```sh
helm upgrade --install moonin-platform oci://ghcr.io/moonin-lab/moonin-platform --version 0.1.55 --namespace arguz --create-namespace --values production-values.yaml
```

The publishing workflow updates the chart version and the OCI install commands
when a version tag is released.

## AI Sync Configuration

AI Sync is a Helm-managed CronJob on the existing `*/30 * * * *` schedule and
requires one OpenAI-compatible endpoint for the installation. Vertex is not
supported. The installer prompts for endpoint, model, and API key, then creates
the required Kubernetes Secret before deploying the chart. The CronJob does not
use a dedicated ServiceAccount or mount a Kubernetes service-account token.

The chart references only the name of the existing Secret:

```yaml
moonin-ai-sync:
  configSecret:
    existingSecret: moonin-ai-sync-config
```

The installer must provision that Secret before the job runs, in
`moonin-ai-sync.namespace` (default `moonin`), with these environment keys:

| Secret Key | Contract |
| --- | --- |
| `AI_SYNC_PROVIDER` | Must be `openai-compatible`. |
| `AI_SYNC_ENDPOINT` | OpenAI-compatible API endpoint. |
| `AI_SYNC_API_KEY` | Provider credential. |
| `AI_MODEL` | Model selected by the installer. |

The chart imports the existing Secret through `envFrom.secretRef`; it does not
create it, inspect its contents, or put provider credentials in Helm values or
rendered manifests. The chart schema requires a non-empty Secret reference, and
Kubernetes requires that Secret to exist before the CronJob can start. The
service-account token is not mounted. Keep this dedicated provider Secret limited
to the four keys above; it is not a replacement for database or license Secrets.

Run the focused render and lint regression tests (Helm and Ruby required):

```sh
ruby tests/ai_sync_render_test.rb
```

Before publishing, `bash scripts/verify-multiarch-images.sh .` checks that all
images rendered by the default Platform values (including Helm test and
bootstrap hooks) publish both `linux/amd64` and `linux/arm64` manifests.

### Catálogo de seguridad de runtime

Aplique primero las migraciones de Runtime Security desde Moonin API o Moonin Installer.

Para instalaciones de producción con varios nodos elegibles, configure
`moonin-ingestion-api.queryApi.replicaCount: 2` en sus valores de Helm. Esto
habilita un presupuesto de disrupción para desalojos voluntarios y favorece la
distribución de las réplicas de Query entre nodos. Verifique la distribución
real tras el despliegue. Mantenga también un mínimo de dos réplicas del Portal
(`moonin-portal-ui.autoscaling.minReplicas` si usa HPA) y valide por separado
la redundancia del ingress y de las dependencias de datos. El presupuesto no
protege contra la pérdida abrupta de un nodo ni hace redundantes esas dependencias.
Moonin Installer deja el esquema del catálogo, los avisos del proveedor y los registros
de publicación y las muestras de decisión en la versión 16.
El archivo que se entrega a `moonin-installer --values` puede configurar los
componentes opcionales y las referencias inmutables de las imágenes de la misma release.
Los valores `image.reference` de API, Portal, Ingestion, Worker y Query aceptan
referencias completas por digest. Los jobs de bootstrap comparten la misma
referencia de imagen que Worker.

En `0.1.48` los ocho índices multiarch se publicaron desde local y quedaron
fijados por digest. Esta publicación de imágenes no incluye firma OIDC.
Desde `0.1.49` el chart de Platform habilita el catálogo, el evaluador y el
sender por defecto. Las tres imágenes se pueden descargar de GHCR sin
credenciales. El evaluador usa el Redis de Query incluido en el chart salvo
que se configure `runtimeSecurityNotifications.redisAddress`. El sender se
crea con cero réplicas hasta configurar `sender.destinationsSecret` con un
Secret existente en el namespace del release. Para cambiar una imagen fijada,
sobrescriba `image.reference`
o vacíelo explícitamente antes de usar `image.repository` y `image.tag`.

El workflow `publish-runtime-candidate.yml` requiere commits revisados, el entorno
protegido `runtime-security-release` y un token de lectura para los cuatro
repositorios fuente en `MOONIN_RELEASE_SOURCE_TOKEN`. Publica las dos
arquitecturas, comprueba el índice y firma por digest con la identidad OIDC
del workflow. Los archivos de salida conservan la referencia y el commit.
En `runtime-security-release` y `runtime-policy-publication`, designe revisores
en GitHub y active la opción para impedir la autoaprobación. El workflow verifica
estas reglas antes de publicar.
El workflow del chart verifica la firma del digest OCI antes de actualizar su
repositorio Helm.

Para preparar la release de Platform, descargue los ocho artefactos `*-digest`
del workflow de candidatos. Confirme que cada referencia apunta al índice de
`linux/amd64` y `linux/arm64` y que su firma corresponde al workflow. En
`values.yaml`, fije las cinco referencias `image.reference` (API, Portal,
Ingestion, Worker y Query) y las tres referencias de catálogo, evaluador y
sender.
Incremente `version` en `Chart.yaml` y use el tag de las imágenes en `appVersion`.
Genere y pruebe primero el archivo `.tgz`; Installer admite `--chart-archive`.
Después de verificar las imágenes, publique un tag estable `vX.Y.Z` que coincida
exactamente con `Chart.yaml`: Installer lo considera automáticamente al buscar
la versión más reciente. Verifique también el resultado de la publicación OCI
y del repositorio Helm.

```yaml
moonin-api:
  runtimeSecurity:
    signingSecret: runtime-policy-signing
    signingKey: RUNTIME_SECURITY_SIGNING_SEED
    ociRepository: ghcr.io/moonin-lab/moonin-runtime-policies
    publicationTrustSecret: runtime-policy-trust
moonin-ingestion-api:
  vulnerabilityCatalog:
    enabled: true
  runtimeSecurityNotifications:
    enabled: true
    legacyClusters: []
    sender:
      enabled: true
      destinationsSecret: runtime-siem
```

El job de catálogo requiere almacenamiento persistente para la base de Aqua y
acceso HTTPS a GHCR, los registros autorizados, Canonical y los repositorios
AL2023. El perfil opcional de
EBS CSI se configura en el chart de agente con
`Moonin-Node-Agent.runtimeSecurity.eksMetadataDigest` y el digest confirmado del
contenedor. La evaluación de notificaciones requiere Redis, JetStream y las
migraciones `001`–`003` de `Moonin-Alerting` aplicadas a la base de `db-secret`.
Estas migraciones son adicionales a la versión 16 de Moonin Installer. Las reglas
se crean por organización y deben elegir el endpoint
`/events/security` y sus canales.

Antes de `platform install` o `platform upgrade`, aplique ambos conjuntos de
migraciones a la base del Secret `db-secret`. `platform upgrade` no aplica SQL.
Moonin Installer `v0.1.0-rc.8` o posterior comprueba ambos esquemas antes de aplicar Helm. El equipo que
ejecuta Installer debe poder conectarse a PostgreSQL con el DSN del Secret del
release. Los hooks del chart ejecutan el bootstrap de ClickHouse y JetStream.

El hook de ClickHouse necesita un DSN alcanzable con permisos de creación y, si
`clickhouse.requireReplication` está activo, un ClickHouse configurado con Keeper
y macros de replicación. Si usa celdas adicionales, configure
`moonin-ingestion-api.clickhouse.cellDSNMapKey` con la clave del Secret de ClickHouse
que contiene el mapa JSON de ID de celda a DSN. El bootstrap y los workers leen ese
mismo mapa. El bootstrap valida el motor y la retención de las tablas de seguridad
existentes; no cambia automáticamente su motor ni su TTL.

Para OTLP configure un canal `runtime_security_otlp` con
`{"destination_id":"mi-siem"}`. En el Secret `runtime-siem`, la clave
`destinations.json` contiene un mapa del ID a las propiedades
`organization_id`, `url` HTTPS terminada en `/v1/logs` y `bearer_token`
opcional. El sender compara la organización antes de entregar y conserva el estado
de entrega en Alerting. Si la instalación ya tiene un sender que usa la misma
base, actualícelo a esta versión o configure esta instancia como su reemplazo.
Los fallos transitorios OTLP se reintentan con backoff incluso después del límite
de otros canales; los rechazos permanentes quedan registrados para revisión
operativa. Supervise la antigüedad y el tamaño de las entregas fallidas.
Los IDs de clúster en `legacyClusters` restauran la clasificación anterior en
Query y en el evaluador. El cambio se revierte removiendo el ID y actualizando el
mismo release.

El workflow manual de políticas verifica una aprobación firmada exportada desde
Moonin API antes de publicar por OCI. Requiere el entorno protegido
`runtime-policy-publication`, la clave pública de aprobación y el repositorio
privado de políticas configurados como variables de entorno de GitHub Actions.
La firma OCI usa la identidad OIDC del workflow. Después de verificarla, CI firma
el comprobante con el secreto Ed25519 en PEM `MOONIN_POLICY_RECEIPT_SIGNING_KEY`.
El Secret de Kubernetes `runtime-policy-trust` contiene la parte pública Ed25519
de 32 bytes codificada en base64 en `RUNTIME_SECURITY_PUBLISHER_PUBLIC_KEYS`.
Para rotar claves, se permiten varias claves separadas por coma. Use
`RUNTIME_SECURITY_APPROVAL_PUBLIC_KEYS` en el mismo Secret para conservar
revisiones de una clave de aprobación anterior durante la rotación, si procede.
Importe en Portal el comprobante JSON del workflow para registrar la referencia
OCI inmutable antes de activar. El digest del documento sigue vinculado a la
autorización firmada que reciben los clientes con el contrato inline.

La configuración predeterminada procesa registros públicos. Para habilitar un
registro privado en una instalación acotada a una organización, indique
`vulnerabilityCatalog.organizationID`, `vulnerabilityCatalog.registrySecret`
y la lista `vulnerabilityCatalog.registries`. El Secret contiene
`.dockerconfigjson` con las credenciales de lectura. El escáner acota la consulta
de inventario al ID configurado y pasa al subproceso únicamente su configuración
de registro. Cada instalación con caché propia conserva su copia verificada de la
misma base global.

Revocar una política retira la autorización de su scope mediante una asignación
firmada en modo observación. Los acuses se evalúan dentro de su sesión y su
ventana de frescura. Las asociaciones a CVE documentan una evaluación, sombra o
un canario de laboratorio con el alcance de la revisión y del inventario vigente.
