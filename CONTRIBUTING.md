# Contribuir a InstalaSkill

Gracias por aportar. Este proyecto sigue el estandar NORMA.

## Licencia

Las contribuciones se aceptan bajo la licencia del proyecto (ver `LICENSE` y
`LICENSING.md`) y requieren la certificacion DCO. No se exige CLA.

## Firma DCO

Cada commit debe incluir:

```text
Signed-off-by: Nombre <correo>
```

```bash
git commit -s -m "Descripcion del cambio"
```

Si la olvidaste: `git commit --amend -s --no-edit` o `git rebase --signoff <base>`.

Antes de contribuir, comprueba el requisito del repositorio:

```bash
"<ruta-gtm>/lanzador.cmd" git contrib-check
```

No se exige CLA en este repositorio; únicamente se exige DCO (`git commit -s`).
Si un repositorio externo exige acuerdo de contribuidor, solo la persona física puede firmarlo;
un agente nunca firma en nombre de nadie.

## Verificacion antes de enviar

```bash
norma --modo vibecoding auditar documentacion --repo .
norma --modo vibecoding auditar seguridad --repo .
norma --modo vibecoding verificar --repo .
```

## Pull requests

- Un PR, un proposito.
- Commits firmados con DCO.
- CI en verde.
- Actualiza `CHANGELOG.md` y la documentacion cuando proceda.
- No mezcles cambios de formato con cambios funcionales.

## Seguridad

No publiques vulnerabilidades en incidencias abiertas; usa el aviso privado de
seguridad de GitHub o contacta con el autor.
