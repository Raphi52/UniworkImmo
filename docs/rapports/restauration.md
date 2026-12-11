# Restauration vérifiée

Rapport écrit par `scripts\restaurer.ps1` le 11/12/2026 à 23:14 ; il est réécrit à chaque rejeu.

Résultat : **667 tables sur 667 identiques**, 0 écart — code de sortie 0.

## Rejouer

```powershell
.\scripts\env.ps1 start
.\scripts\sauvegarder.ps1
.\scripts\restaurer.ps1 -Rapport docs\rapports\restauration.md
```

## Ce qui a été fait

| Étape | Constat |
|---|---|
| Cible | PostgreSQL local de `scripts\env.ps1` (127.0.0.1:55432) |
| Sauvegarde | `uniwork-20261211-230309.dump` — 405,8 Mo, format custom (`pg_dump --format=custom`), commencée le 11/12/2026 à 23:03:09, durée 140 s |
| Base source | `uniwork` — 2,66 Go, PostgreSQL 16.16, PostGIS 3.7.0 |
| Empreinte | SHA-256 `5dcef4eb98b13bfd633d33654b41d5ae1785e85542f285d72c6cbd099bb39fb0` recalculée = celle du manifeste |
| Comptages de référence | comptés dans la transaction qui a exporté l'instantané lu par `pg_dump` (manifeste `uniwork-20261211-230309.json` : « comptages et pg_dump sur le meme instantane (pg_export_snapshot, REPEATABLE READ) ») |
| Base restaurée | `uniwork_restauration`, créée vide (0 table) par le script, propriétaire `uniwork` ; la base source n'est pas touchée |
| Restauration | `pg_restore --jobs 4 --exit-on-error` : 523 s, puis `vacuumdb --analyze-only` : 4 s |
| Taille restaurée | 1,89 Go (la base source garde l'espace mort laissé par les imports successifs ; la restauration ne le recrée pas) |
| Comparaison | `count(*)` exact de chaque table des deux côtés : 667 tables, 4 117 252 lignes sauvegardées, 4 117 252 lignes restaurées |
| Base de vérification | supprimée après la comparaison (1,89 Go libérés ; `-Garder` pour la conserver) |

## Comptages table par table

| Table | Sauvegarde | Restauration | Verdict |
|---|---:|---:|---|
| `app.compte` | 1 | 1 | identique |
| `app.recherche_enregistree` | 0 | 0 | identique |
| `app.recherche_vue` | 0 | 0 | identique |
| `app.session` | 164 | 164 | identique |
| `app.suivi` | 2 | 2 | identique |
| `public.alembic_version` | 1 | 1 | identique |
| `public.batiment` | 465 492 | 465 492 | identique |
| `public.commune` | 54 | 54 | identique |
| `public.document_urbanisme` | 44 | 44 | identique |
| `public.import_job` | 12 | 12 | identique |
| `public.mutation` | 43 215 | 43 215 | identique |
| `public.mutation_parcelle` | 65 110 | 65 110 | identique |
| `public.parcelle` | 307 530 | 307 530 | identique |
| `public.parcelle_batiment` | 824 440 | 824 440 | identique |
| `public.parcelle_contrainte` | 775 354 | 775 354 | identique |
| `public.parcelle_note` | 307 530 | 307 530 | identique |
| `public.parcelle_zone` | 378 036 | 378 036 | identique |
| `public.prescription` | 24 400 | 24 400 | identique |
| `public.servitude` | 994 | 994 | identique |
| `public.source_version` | 1 165 | 1 165 | identique |
| `public.spatial_ref_sys` | 8 500 | 8 500 | identique |
| `public.zone_risque` | 172 | 172 | identique |
| `public.zone_urba` | 4 007 | 4 007 | identique |
| `staging.batiment_bdtopo_37006` | 2 812 | 2 812 | identique |
| `staging.batiment_bdtopo_37014` | 3 269 | 3 269 | identique |
| `staging.batiment_bdtopo_37015` | 3 223 | 3 223 | identique |
| `staging.batiment_bdtopo_37018` | 6 434 | 6 434 | identique |
| `staging.batiment_bdtopo_37025` | 781 | 781 | identique |
| `staging.batiment_bdtopo_37038` | 1 292 | 1 292 | identique |
| `staging.batiment_bdtopo_37050` | 6 332 | 6 332 | identique |
| `staging.batiment_bdtopo_37052` | 1 359 | 1 359 | identique |
| `staging.batiment_bdtopo_37054` | 2 836 | 2 836 | identique |
| `staging.batiment_bdtopo_37056` | 754 | 754 | identique |
| `staging.batiment_bdtopo_37067` | 1 904 | 1 904 | identique |
| `staging.batiment_bdtopo_37099` | 1 051 | 1 051 | identique |
| `staging.batiment_bdtopo_37104` | 5 270 | 5 270 | identique |
| `staging.batiment_bdtopo_37109` | 8 201 | 8 201 | identique |
| `staging.batiment_bdtopo_37122` | 14 814 | 14 814 | identique |
| `staging.batiment_bdtopo_37124` | 2 095 | 2 095 | identique |
| `staging.batiment_bdtopo_37128` | 1 693 | 1 693 | identique |
| `staging.batiment_bdtopo_37139` | 3 848 | 3 848 | identique |
| `staging.batiment_bdtopo_37151` | 2 560 | 2 560 | identique |
| `staging.batiment_bdtopo_37152` | 2 129 | 2 129 | identique |
| `staging.batiment_bdtopo_37153` | 3 743 | 3 743 | identique |
| `staging.batiment_bdtopo_37154` | 3 757 | 3 757 | identique |
| `staging.batiment_bdtopo_37156` | 9 395 | 9 395 | identique |
| `staging.batiment_bdtopo_37159` | 6 752 | 6 752 | identique |
| `staging.batiment_bdtopo_37172` | 3 332 | 3 332 | identique |
| `staging.batiment_bdtopo_37179` | 2 542 | 2 542 | identique |
| `staging.batiment_bdtopo_37186` | 848 | 848 | identique |
| `staging.batiment_bdtopo_37194` | 1 927 | 1 927 | identique |
| `staging.batiment_bdtopo_37195` | 4 365 | 4 365 | identique |
| `staging.batiment_bdtopo_37197` | 1 182 | 1 182 | identique |
| `staging.batiment_bdtopo_37200` | 1 180 | 1 180 | identique |
| `staging.batiment_bdtopo_37203` | 3 229 | 3 229 | identique |
| `staging.batiment_bdtopo_37205` | 1 432 | 1 432 | identique |
| `staging.batiment_bdtopo_37208` | 10 398 | 10 398 | identique |
| `staging.batiment_bdtopo_37211` | 3 244 | 3 244 | identique |
| `staging.batiment_bdtopo_37212` | 838 | 838 | identique |
| `staging.batiment_bdtopo_37214` | 8 939 | 8 939 | identique |
| `staging.batiment_bdtopo_37217` | 1 224 | 1 224 | identique |
| `staging.batiment_bdtopo_37219` | 1 253 | 1 253 | identique |
| `staging.batiment_bdtopo_37233` | 8 783 | 8 783 | identique |
| `staging.batiment_bdtopo_37243` | 3 399 | 3 399 | identique |
| `staging.batiment_bdtopo_37250` | 2 900 | 2 900 | identique |
| `staging.batiment_bdtopo_37257` | 1 770 | 1 770 | identique |
| `staging.batiment_bdtopo_37261` | 42 808 | 42 808 | identique |
| `staging.batiment_bdtopo_37263` | 2 072 | 2 072 | identique |
| `staging.batiment_bdtopo_37264` | 1 349 | 1 349 | identique |
| `staging.batiment_bdtopo_37266` | 5 696 | 5 696 | identique |
| `staging.batiment_bdtopo_37267` | 3 127 | 3 127 | identique |
| `staging.batiment_bdtopo_37270` | 2 915 | 2 915 | identique |
| `staging.batiment_bdtopo_37271` | 1 394 | 1 394 | identique |
| `staging.batiment_bdtopo_37272` | 1 304 | 1 304 | identique |
| `staging.batiment_bdtopo_37273` | 3 915 | 3 915 | identique |
| `staging.batiment_bdtopo_37278` | 1 061 | 1 061 | identique |
| `staging.batiment_bdtopo_37281` | 3 512 | 3 512 | identique |
| `staging.batiment_cadastre_37006` | 2 899 | 2 899 | identique |
| `staging.batiment_cadastre_37014` | 3 262 | 3 262 | identique |
| `staging.batiment_cadastre_37015` | 3 347 | 3 347 | identique |
| `staging.batiment_cadastre_37018` | 6 801 | 6 801 | identique |
| `staging.batiment_cadastre_37025` | 795 | 795 | identique |
| `staging.batiment_cadastre_37038` | 1 303 | 1 303 | identique |
| `staging.batiment_cadastre_37050` | 6 542 | 6 542 | identique |
| `staging.batiment_cadastre_37052` | 1 417 | 1 417 | identique |
| `staging.batiment_cadastre_37054` | 3 054 | 3 054 | identique |
| `staging.batiment_cadastre_37056` | 730 | 730 | identique |
| `staging.batiment_cadastre_37067` | 1 898 | 1 898 | identique |
| `staging.batiment_cadastre_37099` | 1 082 | 1 082 | identique |
| `staging.batiment_cadastre_37104` | 5 422 | 5 422 | identique |
| `staging.batiment_cadastre_37109` | 8 661 | 8 661 | identique |
| `staging.batiment_cadastre_37122` | 15 380 | 15 380 | identique |
| `staging.batiment_cadastre_37124` | 2 144 | 2 144 | identique |
| `staging.batiment_cadastre_37128` | 1 709 | 1 709 | identique |
| `staging.batiment_cadastre_37139` | 3 938 | 3 938 | identique |
| `staging.batiment_cadastre_37151` | 2 687 | 2 687 | identique |
| `staging.batiment_cadastre_37152` | 2 159 | 2 159 | identique |
| `staging.batiment_cadastre_37153` | 4 090 | 4 090 | identique |
| `staging.batiment_cadastre_37154` | 3 901 | 3 901 | identique |
| `staging.batiment_cadastre_37156` | 10 640 | 10 640 | identique |
| `staging.batiment_cadastre_37159` | 7 000 | 7 000 | identique |
| `staging.batiment_cadastre_37172` | 3 623 | 3 623 | identique |
| `staging.batiment_cadastre_37179` | 2 633 | 2 633 | identique |
| `staging.batiment_cadastre_37186` | 919 | 919 | identique |
| `staging.batiment_cadastre_37194` | 2 040 | 2 040 | identique |
| `staging.batiment_cadastre_37195` | 4 483 | 4 483 | identique |
| `staging.batiment_cadastre_37197` | 1 183 | 1 183 | identique |
| `staging.batiment_cadastre_37200` | 1 131 | 1 131 | identique |
| `staging.batiment_cadastre_37203` | 3 368 | 3 368 | identique |
| `staging.batiment_cadastre_37205` | 1 359 | 1 359 | identique |
| `staging.batiment_cadastre_37208` | 10 734 | 10 734 | identique |
| `staging.batiment_cadastre_37211` | 3 294 | 3 294 | identique |
| `staging.batiment_cadastre_37212` | 900 | 900 | identique |
| `staging.batiment_cadastre_37214` | 9 312 | 9 312 | identique |
| `staging.batiment_cadastre_37217` | 1 312 | 1 312 | identique |
| `staging.batiment_cadastre_37219` | 1 281 | 1 281 | identique |
| `staging.batiment_cadastre_37233` | 9 102 | 9 102 | identique |
| `staging.batiment_cadastre_37243` | 3 634 | 3 634 | identique |
| `staging.batiment_cadastre_37250` | 2 935 | 2 935 | identique |
| `staging.batiment_cadastre_37257` | 1 833 | 1 833 | identique |
| `staging.batiment_cadastre_37261` | 44 157 | 44 157 | identique |
| `staging.batiment_cadastre_37263` | 2 174 | 2 174 | identique |
| `staging.batiment_cadastre_37264` | 1 346 | 1 346 | identique |
| `staging.batiment_cadastre_37266` | 5 634 | 5 634 | identique |
| `staging.batiment_cadastre_37267` | 3 323 | 3 323 | identique |
| `staging.batiment_cadastre_37270` | 3 048 | 3 048 | identique |
| `staging.batiment_cadastre_37271` | 1 405 | 1 405 | identique |
| `staging.batiment_cadastre_37272` | 1 402 | 1 402 | identique |
| `staging.batiment_cadastre_37273` | 4 018 | 4 018 | identique |
| `staging.batiment_cadastre_37278` | 1 129 | 1 129 | identique |
| `staging.batiment_cadastre_37281` | 3 679 | 3 679 | identique |
| `staging.commune_37006` | 1 | 1 | identique |
| `staging.commune_37014` | 1 | 1 | identique |
| `staging.commune_37015` | 1 | 1 | identique |
| `staging.commune_37018` | 1 | 1 | identique |
| `staging.commune_37025` | 1 | 1 | identique |
| `staging.commune_37038` | 1 | 1 | identique |
| `staging.commune_37050` | 1 | 1 | identique |
| `staging.commune_37052` | 1 | 1 | identique |
| `staging.commune_37054` | 1 | 1 | identique |
| `staging.commune_37056` | 1 | 1 | identique |
| `staging.commune_37067` | 1 | 1 | identique |
| `staging.commune_37099` | 1 | 1 | identique |
| `staging.commune_37104` | 1 | 1 | identique |
| `staging.commune_37109` | 1 | 1 | identique |
| `staging.commune_37122` | 1 | 1 | identique |
| `staging.commune_37124` | 1 | 1 | identique |
| `staging.commune_37128` | 1 | 1 | identique |
| `staging.commune_37139` | 1 | 1 | identique |
| `staging.commune_37151` | 1 | 1 | identique |
| `staging.commune_37152` | 1 | 1 | identique |
| `staging.commune_37153` | 1 | 1 | identique |
| `staging.commune_37154` | 1 | 1 | identique |
| `staging.commune_37156` | 1 | 1 | identique |
| `staging.commune_37159` | 1 | 1 | identique |
| `staging.commune_37172` | 1 | 1 | identique |
| `staging.commune_37179` | 1 | 1 | identique |
| `staging.commune_37186` | 1 | 1 | identique |
| `staging.commune_37194` | 1 | 1 | identique |
| `staging.commune_37195` | 1 | 1 | identique |
| `staging.commune_37197` | 1 | 1 | identique |
| `staging.commune_37200` | 1 | 1 | identique |
| `staging.commune_37203` | 1 | 1 | identique |
| `staging.commune_37205` | 1 | 1 | identique |
| `staging.commune_37208` | 1 | 1 | identique |
| `staging.commune_37211` | 1 | 1 | identique |
| `staging.commune_37212` | 1 | 1 | identique |
| `staging.commune_37214` | 1 | 1 | identique |
| `staging.commune_37217` | 1 | 1 | identique |
| `staging.commune_37219` | 1 | 1 | identique |
| `staging.commune_37233` | 1 | 1 | identique |
| `staging.commune_37243` | 1 | 1 | identique |
| `staging.commune_37250` | 1 | 1 | identique |
| `staging.commune_37257` | 1 | 1 | identique |
| `staging.commune_37261` | 1 | 1 | identique |
| `staging.commune_37263` | 1 | 1 | identique |
| `staging.commune_37264` | 1 | 1 | identique |
| `staging.commune_37266` | 1 | 1 | identique |
| `staging.commune_37267` | 1 | 1 | identique |
| `staging.commune_37270` | 1 | 1 | identique |
| `staging.commune_37271` | 1 | 1 | identique |
| `staging.commune_37272` | 1 | 1 | identique |
| `staging.commune_37273` | 1 | 1 | identique |
| `staging.commune_37278` | 1 | 1 | identique |
| `staging.commune_37281` | 1 | 1 | identique |
| `staging.document_urbanisme_37006` | 1 | 1 | identique |
| `staging.document_urbanisme_37014` | 1 | 1 | identique |
| `staging.document_urbanisme_37015` | 1 | 1 | identique |
| `staging.document_urbanisme_37018` | 1 | 1 | identique |
| `staging.document_urbanisme_37025` | 1 | 1 | identique |
| `staging.document_urbanisme_37038` | 1 | 1 | identique |
| `staging.document_urbanisme_37050` | 1 | 1 | identique |
| `staging.document_urbanisme_37052` | 1 | 1 | identique |
| `staging.document_urbanisme_37054` | 1 | 1 | identique |
| `staging.document_urbanisme_37056` | 0 | 0 | identique |
| `staging.document_urbanisme_37067` | 1 | 1 | identique |
| `staging.document_urbanisme_37099` | 1 | 1 | identique |
| `staging.document_urbanisme_37104` | 1 | 1 | identique |
| `staging.document_urbanisme_37109` | 1 | 1 | identique |
| `staging.document_urbanisme_37122` | 1 | 1 | identique |
| `staging.document_urbanisme_37124` | 1 | 1 | identique |
| `staging.document_urbanisme_37128` | 1 | 1 | identique |
| `staging.document_urbanisme_37139` | 1 | 1 | identique |
| `staging.document_urbanisme_37151` | 1 | 1 | identique |
| `staging.document_urbanisme_37152` | 1 | 1 | identique |
| `staging.document_urbanisme_37153` | 1 | 1 | identique |
| `staging.document_urbanisme_37154` | 1 | 1 | identique |
| `staging.document_urbanisme_37156` | 1 | 1 | identique |
| `staging.document_urbanisme_37159` | 1 | 1 | identique |
| `staging.document_urbanisme_37172` | 1 | 1 | identique |
| `staging.document_urbanisme_37179` | 1 | 1 | identique |
| `staging.document_urbanisme_37186` | 1 | 1 | identique |
| `staging.document_urbanisme_37194` | 1 | 1 | identique |
| `staging.document_urbanisme_37195` | 1 | 1 | identique |
| `staging.document_urbanisme_37197` | 1 | 1 | identique |
| `staging.document_urbanisme_37200` | 0 | 0 | identique |
| `staging.document_urbanisme_37203` | 1 | 1 | identique |
| `staging.document_urbanisme_37205` | 1 | 1 | identique |
| `staging.document_urbanisme_37208` | 1 | 1 | identique |
| `staging.document_urbanisme_37211` | 1 | 1 | identique |
| `staging.document_urbanisme_37212` | 1 | 1 | identique |
| `staging.document_urbanisme_37214` | 1 | 1 | identique |
| `staging.document_urbanisme_37217` | 1 | 1 | identique |
| `staging.document_urbanisme_37219` | 1 | 1 | identique |
| `staging.document_urbanisme_37233` | 1 | 1 | identique |
| `staging.document_urbanisme_37243` | 1 | 1 | identique |
| `staging.document_urbanisme_37250` | 1 | 1 | identique |
| `staging.document_urbanisme_37257` | 1 | 1 | identique |
| `staging.document_urbanisme_37261` | 2 | 2 | identique |
| `staging.document_urbanisme_37263` | 1 | 1 | identique |
| `staging.document_urbanisme_37264` | 1 | 1 | identique |
| `staging.document_urbanisme_37266` | 1 | 1 | identique |
| `staging.document_urbanisme_37267` | 1 | 1 | identique |
| `staging.document_urbanisme_37270` | 1 | 1 | identique |
| `staging.document_urbanisme_37271` | 1 | 1 | identique |
| `staging.document_urbanisme_37272` | 1 | 1 | identique |
| `staging.document_urbanisme_37273` | 1 | 1 | identique |
| `staging.document_urbanisme_37278` | 1 | 1 | identique |
| `staging.document_urbanisme_37281` | 1 | 1 | identique |
| `staging.mutation_37006` | 318 | 318 | identique |
| `staging.mutation_37014` | 474 | 474 | identique |
| `staging.mutation_37015` | 322 | 322 | identique |
| `staging.mutation_37018` | 710 | 710 | identique |
| `staging.mutation_37025` | 63 | 63 | identique |
| `staging.mutation_37038` | 115 | 115 | identique |
| `staging.mutation_37050` | 1 488 | 1 488 | identique |
| `staging.mutation_37052` | 211 | 211 | identique |
| `staging.mutation_37054` | 231 | 231 | identique |
| `staging.mutation_37056` | 65 | 65 | identique |
| `staging.mutation_37067` | 228 | 228 | identique |
| `staging.mutation_37099` | 111 | 111 | identique |
| `staging.mutation_37104` | 619 | 619 | identique |
| `staging.mutation_37109` | 1 026 | 1 026 | identique |
| `staging.mutation_37122` | 3 855 | 3 855 | identique |
| `staging.mutation_37124` | 313 | 313 | identique |
| `staging.mutation_37128` | 175 | 175 | identique |
| `staging.mutation_37139` | 446 | 446 | identique |
| `staging.mutation_37151` | 250 | 250 | identique |
| `staging.mutation_37152` | 164 | 164 | identique |
| `staging.mutation_37153` | 482 | 482 | identique |
| `staging.mutation_37154` | 500 | 500 | identique |
| `staging.mutation_37156` | 1 376 | 1 376 | identique |
| `staging.mutation_37159` | 631 | 631 | identique |
| `staging.mutation_37172` | 353 | 353 | identique |
| `staging.mutation_37179` | 281 | 281 | identique |
| `staging.mutation_37186` | 97 | 97 | identique |
| `staging.mutation_37194` | 188 | 188 | identique |
| `staging.mutation_37195` | 1 367 | 1 367 | identique |
| `staging.mutation_37197` | 97 | 97 | identique |
| `staging.mutation_37200` | 202 | 202 | identique |
| `staging.mutation_37203` | 400 | 400 | identique |
| `staging.mutation_37205` | 176 | 176 | identique |
| `staging.mutation_37208` | 1 285 | 1 285 | identique |
| `staging.mutation_37211` | 330 | 330 | identique |
| `staging.mutation_37212` | 84 | 84 | identique |
| `staging.mutation_37214` | 1 945 | 1 945 | identique |
| `staging.mutation_37217` | 192 | 192 | identique |
| `staging.mutation_37219` | 97 | 97 | identique |
| `staging.mutation_37233` | 1 122 | 1 122 | identique |
| `staging.mutation_37243` | 341 | 341 | identique |
| `staging.mutation_37250` | 331 | 331 | identique |
| `staging.mutation_37257` | 183 | 183 | identique |
| `staging.mutation_37261` | 16 561 | 16 561 | identique |
| `staging.mutation_37263` | 232 | 232 | identique |
| `staging.mutation_37264` | 173 | 173 | identique |
| `staging.mutation_37266` | 697 | 697 | identique |
| `staging.mutation_37267` | 347 | 347 | identique |
| `staging.mutation_37270` | 501 | 501 | identique |
| `staging.mutation_37271` | 153 | 153 | identique |
| `staging.mutation_37272` | 164 | 164 | identique |
| `staging.mutation_37273` | 570 | 570 | identique |
| `staging.mutation_37278` | 101 | 101 | identique |
| `staging.mutation_37281` | 472 | 472 | identique |
| `staging.mutation_parcelle_37006` | 735 | 735 | identique |
| `staging.mutation_parcelle_37014` | 1 023 | 1 023 | identique |
| `staging.mutation_parcelle_37015` | 722 | 722 | identique |
| `staging.mutation_parcelle_37018` | 1 126 | 1 126 | identique |
| `staging.mutation_parcelle_37025` | 124 | 124 | identique |
| `staging.mutation_parcelle_37038` | 255 | 255 | identique |
| `staging.mutation_parcelle_37050` | 2 193 | 2 193 | identique |
| `staging.mutation_parcelle_37052` | 788 | 788 | identique |
| `staging.mutation_parcelle_37054` | 404 | 404 | identique |
| `staging.mutation_parcelle_37056` | 160 | 160 | identique |
| `staging.mutation_parcelle_37067` | 419 | 419 | identique |
| `staging.mutation_parcelle_37099` | 223 | 223 | identique |
| `staging.mutation_parcelle_37104` | 1 345 | 1 345 | identique |
| `staging.mutation_parcelle_37109` | 1 788 | 1 788 | identique |
| `staging.mutation_parcelle_37122` | 4 914 | 4 914 | identique |
| `staging.mutation_parcelle_37124` | 571 | 571 | identique |
| `staging.mutation_parcelle_37128` | 349 | 349 | identique |
| `staging.mutation_parcelle_37139` | 1 072 | 1 072 | identique |
| `staging.mutation_parcelle_37151` | 401 | 401 | identique |
| `staging.mutation_parcelle_37152` | 267 | 267 | identique |
| `staging.mutation_parcelle_37153` | 908 | 908 | identique |
| `staging.mutation_parcelle_37154` | 883 | 883 | identique |
| `staging.mutation_parcelle_37156` | 2 260 | 2 260 | identique |
| `staging.mutation_parcelle_37159` | 1 018 | 1 018 | identique |
| `staging.mutation_parcelle_37172` | 535 | 535 | identique |
| `staging.mutation_parcelle_37179` | 670 | 670 | identique |
| `staging.mutation_parcelle_37186` | 209 | 209 | identique |
| `staging.mutation_parcelle_37194` | 396 | 396 | identique |
| `staging.mutation_parcelle_37195` | 1 828 | 1 828 | identique |
| `staging.mutation_parcelle_37197` | 215 | 215 | identique |
| `staging.mutation_parcelle_37200` | 482 | 482 | identique |
| `staging.mutation_parcelle_37203` | 773 | 773 | identique |
| `staging.mutation_parcelle_37205` | 439 | 439 | identique |
| `staging.mutation_parcelle_37208` | 1 713 | 1 713 | identique |
| `staging.mutation_parcelle_37211` | 830 | 830 | identique |
| `staging.mutation_parcelle_37212` | 167 | 167 | identique |
| `staging.mutation_parcelle_37214` | 2 402 | 2 402 | identique |
| `staging.mutation_parcelle_37217` | 544 | 544 | identique |
| `staging.mutation_parcelle_37219` | 209 | 209 | identique |
| `staging.mutation_parcelle_37233` | 1 571 | 1 571 | identique |
| `staging.mutation_parcelle_37243` | 614 | 614 | identique |
| `staging.mutation_parcelle_37250` | 695 | 695 | identique |
| `staging.mutation_parcelle_37257` | 332 | 332 | identique |
| `staging.mutation_parcelle_37261` | 18 566 | 18 566 | identique |
| `staging.mutation_parcelle_37263` | 585 | 585 | identique |
| `staging.mutation_parcelle_37264` | 325 | 325 | identique |
| `staging.mutation_parcelle_37266` | 1 353 | 1 353 | identique |
| `staging.mutation_parcelle_37267` | 604 | 604 | identique |
| `staging.mutation_parcelle_37270` | 1 950 | 1 950 | identique |
| `staging.mutation_parcelle_37271` | 383 | 383 | identique |
| `staging.mutation_parcelle_37272` | 435 | 435 | identique |
| `staging.mutation_parcelle_37273` | 1 031 | 1 031 | identique |
| `staging.mutation_parcelle_37278` | 163 | 163 | identique |
| `staging.mutation_parcelle_37281` | 1 143 | 1 143 | identique |
| `staging.parcelle_37006` | 4 749 | 4 749 | identique |
| `staging.parcelle_37014` | 7 330 | 7 330 | identique |
| `staging.parcelle_37015` | 5 519 | 5 519 | identique |
| `staging.parcelle_37018` | 6 627 | 6 627 | identique |
| `staging.parcelle_37025` | 1 318 | 1 318 | identique |
| `staging.parcelle_37038` | 2 338 | 2 338 | identique |
| `staging.parcelle_37050` | 7 538 | 7 538 | identique |
| `staging.parcelle_37052` | 5 864 | 5 864 | identique |
| `staging.parcelle_37054` | 2 965 | 2 965 | identique |
| `staging.parcelle_37056` | 1 441 | 1 441 | identique |
| `staging.parcelle_37067` | 3 304 | 3 304 | identique |
| `staging.parcelle_37099` | 1 944 | 1 944 | identique |
| `staging.parcelle_37104` | 9 306 | 9 306 | identique |
| `staging.parcelle_37109` | 10 393 | 10 393 | identique |
| `staging.parcelle_37122` | 15 776 | 15 776 | identique |
| `staging.parcelle_37124` | 3 390 | 3 390 | identique |
| `staging.parcelle_37128` | 3 246 | 3 246 | identique |
| `staging.parcelle_37139` | 7 896 | 7 896 | identique |
| `staging.parcelle_37151` | 2 081 | 2 081 | identique |
| `staging.parcelle_37152` | 1 978 | 1 978 | identique |
| `staging.parcelle_37153` | 5 757 | 5 757 | identique |
| `staging.parcelle_37154` | 4 292 | 4 292 | identique |
| `staging.parcelle_37156` | 13 621 | 13 621 | identique |
| `staging.parcelle_37159` | 7 111 | 7 111 | identique |
| `staging.parcelle_37172` | 3 317 | 3 317 | identique |
| `staging.parcelle_37179` | 3 276 | 3 276 | identique |
| `staging.parcelle_37186` | 1 658 | 1 658 | identique |
| `staging.parcelle_37194` | 3 494 | 3 494 | identique |
| `staging.parcelle_37195` | 5 079 | 5 079 | identique |
| `staging.parcelle_37197` | 1 659 | 1 659 | identique |
| `staging.parcelle_37200` | 4 014 | 4 014 | identique |
| `staging.parcelle_37203` | 5 711 | 5 711 | identique |
| `staging.parcelle_37205` | 3 460 | 3 460 | identique |
| `staging.parcelle_37208` | 8 327 | 8 327 | identique |
| `staging.parcelle_37211` | 7 926 | 7 926 | identique |
| `staging.parcelle_37212` | 1 452 | 1 452 | identique |
| `staging.parcelle_37214` | 8 245 | 8 245 | identique |
| `staging.parcelle_37217` | 4 561 | 4 561 | identique |
| `staging.parcelle_37219` | 1 719 | 1 719 | identique |
| `staging.parcelle_37233` | 7 026 | 7 026 | identique |
| `staging.parcelle_37243` | 4 538 | 4 538 | identique |
| `staging.parcelle_37250` | 4 357 | 4 357 | identique |
| `staging.parcelle_37257` | 3 022 | 3 022 | identique |
| `staging.parcelle_37261` | 30 668 | 30 668 | identique |
| `staging.parcelle_37263` | 4 802 | 4 802 | identique |
| `staging.parcelle_37264` | 3 116 | 3 116 | identique |
| `staging.parcelle_37266` | 9 304 | 9 304 | identique |
| `staging.parcelle_37267` | 4 570 | 4 570 | identique |
| `staging.parcelle_37270` | 11 158 | 11 158 | identique |
| `staging.parcelle_37271` | 3 525 | 3 525 | identique |
| `staging.parcelle_37272` | 4 085 | 4 085 | identique |
| `staging.parcelle_37273` | 7 241 | 7 241 | identique |
| `staging.parcelle_37278` | 1 465 | 1 465 | identique |
| `staging.parcelle_37281` | 8 971 | 8 971 | identique |
| `staging.prescription_37006` | 164 | 164 | identique |
| `staging.prescription_37014` | 442 | 442 | identique |
| `staging.prescription_37015` | 651 | 651 | identique |
| `staging.prescription_37018` | 192 | 192 | identique |
| `staging.prescription_37025` | 209 | 209 | identique |
| `staging.prescription_37038` | 54 | 54 | identique |
| `staging.prescription_37050` | 329 | 329 | identique |
| `staging.prescription_37052` | 408 | 408 | identique |
| `staging.prescription_37054` | 141 | 141 | identique |
| `staging.prescription_37067` | 124 | 124 | identique |
| `staging.prescription_37099` | 248 | 248 | identique |
| `staging.prescription_37104` | 219 | 219 | identique |
| `staging.prescription_37109` | 450 | 450 | identique |
| `staging.prescription_37122` | 442 | 442 | identique |
| `staging.prescription_37124` | 378 | 378 | identique |
| `staging.prescription_37128` | 29 | 29 | identique |
| `staging.prescription_37139` | 1 725 | 1 725 | identique |
| `staging.prescription_37151` | 179 | 179 | identique |
| `staging.prescription_37152` | 166 | 166 | identique |
| `staging.prescription_37153` | 647 | 647 | identique |
| `staging.prescription_37154` | 74 | 74 | identique |
| `staging.prescription_37156` | 752 | 752 | identique |
| `staging.prescription_37159` | 307 | 307 | identique |
| `staging.prescription_37172` | 57 | 57 | identique |
| `staging.prescription_37179` | 121 | 121 | identique |
| `staging.prescription_37186` | 147 | 147 | identique |
| `staging.prescription_37194` | 807 | 807 | identique |
| `staging.prescription_37195` | 50 | 50 | identique |
| `staging.prescription_37197` | 73 | 73 | identique |
| `staging.prescription_37203` | 158 | 158 | identique |
| `staging.prescription_37205` | 219 | 219 | identique |
| `staging.prescription_37208` | 319 | 319 | identique |
| `staging.prescription_37211` | 469 | 469 | identique |
| `staging.prescription_37212` | 145 | 145 | identique |
| `staging.prescription_37214` | 502 | 502 | identique |
| `staging.prescription_37217` | 296 | 296 | identique |
| `staging.prescription_37219` | 157 | 157 | identique |
| `staging.prescription_37233` | 181 | 181 | identique |
| `staging.prescription_37243` | 160 | 160 | identique |
| `staging.prescription_37250` | 454 | 454 | identique |
| `staging.prescription_37257` | 67 | 67 | identique |
| `staging.prescription_37261` | 8 951 | 8 951 | identique |
| `staging.prescription_37263` | 139 | 139 | identique |
| `staging.prescription_37264` | 199 | 199 | identique |
| `staging.prescription_37266` | 274 | 274 | identique |
| `staging.prescription_37267` | 485 | 485 | identique |
| `staging.prescription_37270` | 619 | 619 | identique |
| `staging.prescription_37271` | 105 | 105 | identique |
| `staging.prescription_37272` | 123 | 123 | identique |
| `staging.prescription_37273` | 213 | 213 | identique |
| `staging.prescription_37278` | 47 | 47 | identique |
| `staging.prescription_37281` | 533 | 533 | identique |
| `staging.servitude_37006` | 8 | 8 | identique |
| `staging.servitude_37014` | 18 | 18 | identique |
| `staging.servitude_37015` | 11 | 11 | identique |
| `staging.servitude_37018` | 15 | 15 | identique |
| `staging.servitude_37025` | 10 | 10 | identique |
| `staging.servitude_37038` | 5 | 5 | identique |
| `staging.servitude_37050` | 10 | 10 | identique |
| `staging.servitude_37052` | 5 | 5 | identique |
| `staging.servitude_37054` | 28 | 28 | identique |
| `staging.servitude_37056` | 8 | 8 | identique |
| `staging.servitude_37067` | 15 | 15 | identique |
| `staging.servitude_37099` | 8 | 8 | identique |
| `staging.servitude_37104` | 11 | 11 | identique |
| `staging.servitude_37109` | 25 | 25 | identique |
| `staging.servitude_37122` | 44 | 44 | identique |
| `staging.servitude_37124` | 28 | 28 | identique |
| `staging.servitude_37128` | 9 | 9 | identique |
| `staging.servitude_37139` | 13 | 13 | identique |
| `staging.servitude_37151` | 5 | 5 | identique |
| `staging.servitude_37152` | 12 | 12 | identique |
| `staging.servitude_37153` | 10 | 10 | identique |
| `staging.servitude_37154` | 6 | 6 | identique |
| `staging.servitude_37156` | 19 | 19 | identique |
| `staging.servitude_37159` | 7 | 7 | identique |
| `staging.servitude_37172` | 6 | 6 | identique |
| `staging.servitude_37179` | 9 | 9 | identique |
| `staging.servitude_37186` | 8 | 8 | identique |
| `staging.servitude_37194` | 3 | 3 | identique |
| `staging.servitude_37195` | 25 | 25 | identique |
| `staging.servitude_37197` | 12 | 12 | identique |
| `staging.servitude_37200` | 7 | 7 | identique |
| `staging.servitude_37203` | 19 | 19 | identique |
| `staging.servitude_37205` | 19 | 19 | identique |
| `staging.servitude_37208` | 23 | 23 | identique |
| `staging.servitude_37211` | 3 | 3 | identique |
| `staging.servitude_37212` | 3 | 3 | identique |
| `staging.servitude_37214` | 29 | 29 | identique |
| `staging.servitude_37217` | 10 | 10 | identique |
| `staging.servitude_37219` | 6 | 6 | identique |
| `staging.servitude_37233` | 24 | 24 | identique |
| `staging.servitude_37243` | 10 | 10 | identique |
| `staging.servitude_37250` | 3 | 3 | identique |
| `staging.servitude_37257` | 5 | 5 | identique |
| `staging.servitude_37261` | 321 | 321 | identique |
| `staging.servitude_37263` | 13 | 13 | identique |
| `staging.servitude_37264` | 6 | 6 | identique |
| `staging.servitude_37266` | 15 | 15 | identique |
| `staging.servitude_37267` | 13 | 13 | identique |
| `staging.servitude_37270` | 19 | 19 | identique |
| `staging.servitude_37271` | 1 | 1 | identique |
| `staging.servitude_37272` | 15 | 15 | identique |
| `staging.servitude_37273` | 14 | 14 | identique |
| `staging.servitude_37278` | 5 | 5 | identique |
| `staging.servitude_37281` | 18 | 18 | identique |
| `staging.zone_inondable_ppri_37006` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37014` | 3 | 3 | identique |
| `staging.zone_inondable_ppri_37015` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37018` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37025` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37038` | 3 | 3 | identique |
| `staging.zone_inondable_ppri_37050` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37052` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37054` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37056` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37067` | 3 | 3 | identique |
| `staging.zone_inondable_ppri_37099` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37104` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37109` | 15 | 15 | identique |
| `staging.zone_inondable_ppri_37122` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37124` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37128` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37139` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37151` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37152` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37153` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37154` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37156` | 5 | 5 | identique |
| `staging.zone_inondable_ppri_37159` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37172` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37179` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37186` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37194` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37195` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37197` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37200` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37203` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37205` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37208` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37211` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37212` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37214` | 10 | 10 | identique |
| `staging.zone_inondable_ppri_37217` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37219` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37233` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37243` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37250` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37257` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37261` | 3 | 3 | identique |
| `staging.zone_inondable_ppri_37263` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37264` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37266` | 1 | 1 | identique |
| `staging.zone_inondable_ppri_37267` | 4 | 4 | identique |
| `staging.zone_inondable_ppri_37270` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37271` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37272` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37273` | 2 | 2 | identique |
| `staging.zone_inondable_ppri_37278` | 0 | 0 | identique |
| `staging.zone_inondable_ppri_37281` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37006` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37014` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37015` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37018` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37025` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37038` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37050` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37052` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37054` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37056` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37067` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37099` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37104` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37109` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37122` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37124` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37128` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37139` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37151` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37152` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37153` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37154` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37156` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37159` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37172` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37179` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37186` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37194` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37195` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37197` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37200` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37203` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37205` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37208` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37211` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37212` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37214` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37217` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37219` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37233` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37243` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37250` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37257` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37261` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37263` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37264` | 2 | 2 | identique |
| `staging.zone_inondable_tri_37266` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37267` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37270` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37271` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37272` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37273` | 3 | 3 | identique |
| `staging.zone_inondable_tri_37278` | 0 | 0 | identique |
| `staging.zone_inondable_tri_37281` | 3 | 3 | identique |
| `staging.zone_urba_37006` | 41 | 41 | identique |
| `staging.zone_urba_37014` | 77 | 77 | identique |
| `staging.zone_urba_37015` | 79 | 79 | identique |
| `staging.zone_urba_37018` | 149 | 149 | identique |
| `staging.zone_urba_37025` | 10 | 10 | identique |
| `staging.zone_urba_37038` | 29 | 29 | identique |
| `staging.zone_urba_37050` | 170 | 170 | identique |
| `staging.zone_urba_37052` | 73 | 73 | identique |
| `staging.zone_urba_37054` | 85 | 85 | identique |
| `staging.zone_urba_37067` | 124 | 124 | identique |
| `staging.zone_urba_37099` | 89 | 89 | identique |
| `staging.zone_urba_37104` | 148 | 148 | identique |
| `staging.zone_urba_37109` | 296 | 296 | identique |
| `staging.zone_urba_37122` | 110 | 110 | identique |
| `staging.zone_urba_37124` | 41 | 41 | identique |
| `staging.zone_urba_37128` | 36 | 36 | identique |
| `staging.zone_urba_37139` | 131 | 131 | identique |
| `staging.zone_urba_37151` | 48 | 48 | identique |
| `staging.zone_urba_37152` | 49 | 49 | identique |
| `staging.zone_urba_37153` | 116 | 116 | identique |
| `staging.zone_urba_37154` | 43 | 43 | identique |
| `staging.zone_urba_37156` | 92 | 92 | identique |
| `staging.zone_urba_37159` | 84 | 84 | identique |
| `staging.zone_urba_37172` | 56 | 56 | identique |
| `staging.zone_urba_37179` | 79 | 79 | identique |
| `staging.zone_urba_37186` | 28 | 28 | identique |
| `staging.zone_urba_37194` | 63 | 63 | identique |
| `staging.zone_urba_37195` | 39 | 39 | identique |
| `staging.zone_urba_37197` | 26 | 26 | identique |
| `staging.zone_urba_37203` | 105 | 105 | identique |
| `staging.zone_urba_37205` | 49 | 49 | identique |
| `staging.zone_urba_37208` | 121 | 121 | identique |
| `staging.zone_urba_37211` | 263 | 263 | identique |
| `staging.zone_urba_37212` | 33 | 33 | identique |
| `staging.zone_urba_37214` | 55 | 55 | identique |
| `staging.zone_urba_37217` | 51 | 51 | identique |
| `staging.zone_urba_37219` | 25 | 25 | identique |
| `staging.zone_urba_37233` | 41 | 41 | identique |
| `staging.zone_urba_37243` | 41 | 41 | identique |
| `staging.zone_urba_37250` | 44 | 44 | identique |
| `staging.zone_urba_37257` | 33 | 33 | identique |
| `staging.zone_urba_37261` | 133 | 133 | identique |
| `staging.zone_urba_37263` | 76 | 76 | identique |
| `staging.zone_urba_37264` | 35 | 35 | identique |
| `staging.zone_urba_37266` | 81 | 81 | identique |
| `staging.zone_urba_37267` | 74 | 74 | identique |
| `staging.zone_urba_37270` | 71 | 71 | identique |
| `staging.zone_urba_37271` | 55 | 55 | identique |
| `staging.zone_urba_37272` | 17 | 17 | identique |
| `staging.zone_urba_37273` | 57 | 57 | identique |
| `staging.zone_urba_37278` | 59 | 59 | identique |
| `staging.zone_urba_37281` | 77 | 77 | identique |
| **Total** | **4 117 252** | **4 117 252** | identique |

## Méthode

- `sauvegarder.ps1` ouvre une transaction `REPEATABLE READ`, exporte son instantané (`pg_export_snapshot`),
  compte chaque table dans cette transaction, puis lance `pg_dump --snapshot` sur le même instantané : les
  comptages de référence décrivent exactement le contenu du dump, même si l'API écrit pendant la sauvegarde.
- `restaurer.ps1` vérifie l'empreinte, restaure dans une base neuve et vide, recompte chaque table
  (`count(*)`, pas d'estimation statistique) et compare les deux listes : une table manquante d'un côté
  compte comme un écart. La base restaurée est ensuite supprimée (`-Garder` pour la conserver).
- La sortie d'erreur des outils (progression de `docker compose cp`, `NOTICE` de `psql`) est réaffichée
  sans être fatale ; seul le code de sortie de chaque outil juge. Les deux scripts se journalisent donc tels
  quels (`2>&1`, `Tee-Object`, tâche planifiée) : test `infra\tests\test_sauvegarde_capture.py`.