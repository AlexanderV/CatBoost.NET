# Звірка еталонної збірки з офіційним CLI релізу v1.2.10

Файл записує `reference/compare.sh`; вручну його не редагують.

**Результат: збіг.**

## Бінарники

| | Реліз (expected) | Еталонна збірка (actual) |
|---|---|---|
| Походження | `catboost-linux-x86_64-1.2.10` | образ `sha256:127cc4ee14605d44c901b43fe05cf9e362800a18d62487aa8ef9955e4ccaee42` |
| SHA-256 | `478dc57f4c19de205b19b709fd4c6af93f79753dc462b6bb49d33c920dddec75` | `07d6a18758f39dea68b4249dea99522ea53ef12c28d4123b53cce9b6386d8639` |
| Коміт із `--version` | `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084` | `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084` |
| Backends | CPU і CUDA (запуск із `--task-type CPU`) | лише CPU |

## Правило порівняння

- З відносним допуском `|a − b| ≤ 1e-09 · max(|a|, |b|)`: `leaf_values`, `leaf_weights` у моделі та колонки прогнозів `Probability`, `RawFormulaVal`.
- Решта полів моделі JSON (borders, спліти, кількість і форма дерев, CTR-таблиці, bias, параметри, метрики навчання) та решта колонок (зокрема `Class`) порівнюються точно.
- NaN та ±Inf мають збігатися за видом.
- Виключені мінливі поля: `model_info.catboost_version_info`, `model_info.model_guid`, `model_info.output_options`, `model_info.train_finish_time`.
- Точність порівняння прогнозів: `calc` друкує щонайбільше 10 значущих цифр, тому прогнози порівняні з цією точністю; значення листків і ваги в JSON порівняні з повною точністю запису моделі.

## Результати

| Набір | Дерев (реліз / збірка) | Значень моделі | Значень прогнозів | Найбільша відносна різниця (модель / прогнози) | Розбіжностей | Результат |
|---|---|---|---|---|---|---|
| adult-logloss | 20 / 20 | 2869 | 404 (101 рядків) | 0 / 0 | 0 | збіг |
| higgs-rmse | 20 / 20 | 3449 | 202 (101 рядків) | 0 / 0 | 0 | збіг |
| cloudness_small-multiclass | 20 / 20 | 7488 | 808 (101 рядків) | 0 / 0 | 0 | збіг |
| querywise-queryrmse | 20 / 20 | 3543 | 1000 (500 рядків) | 0 / 0 | 0 | збіг |
| querywise-yetirank | 20 / 20 | 3546 | 1000 (500 рядків) | 0 / 0 | 0 | збіг |

## Команди та входи

Обидва бінарники запускаються в контейнері еталонного образу з однаковими аргументами, кожен у власному порожньому каталозі. Набори лежать у `catboost/pytest/data` коду в образі.

### adult-logloss

```sh
catboost fit --learn-set /opt/catboost-reference/src/catboost/pytest/data/adult/train_small --column-description /opt/catboost-reference/src/catboost/pytest/data/adult/train.cd --loss-function Logloss --iterations 20 --random-seed 0 -T 1 --task-type CPU --model-format CatboostBinary,Json --model-file model --train-dir train
catboost calc --model-file train/model.bin --input-path /opt/catboost-reference/src/catboost/pytest/data/adult/test_small --column-description /opt/catboost-reference/src/catboost/pytest/data/adult/train.cd -T 1 --prediction-type RawFormulaVal,Probability,Class --output-path predictions.tsv
```

| Файл | SHA-256 |
|---|---|
| `adult/train_small` | `56c68a51666de35a75f67b37ad9a23464d578fde8f0ead930f69b9b4281748d7` |
| `adult/test_small` | `3399c554390c2ffe29086c328220a6f1aca607ddcc2fe9575eafed2506914297` |
| `adult/train.cd` | `fef2b5df1e5cc60443c975ba362f177c6212ab8b89c36bd039fd8515be699251` |

### higgs-rmse

```sh
catboost fit --learn-set /opt/catboost-reference/src/catboost/pytest/data/higgs/train_small --column-description /opt/catboost-reference/src/catboost/pytest/data/higgs/train.cd --loss-function RMSE --iterations 20 --random-seed 0 -T 1 --task-type CPU --model-format CatboostBinary,Json --model-file model --train-dir train
catboost calc --model-file train/model.bin --input-path /opt/catboost-reference/src/catboost/pytest/data/higgs/test_small --column-description /opt/catboost-reference/src/catboost/pytest/data/higgs/train.cd -T 1 --prediction-type RawFormulaVal --output-path predictions.tsv
```

| Файл | SHA-256 |
|---|---|
| `higgs/train_small` | `7a45a0b5cd4701200036d3719ad350ab5a914d1497dba71ad01366dd349cf9ca` |
| `higgs/test_small` | `0987d8e7c8a88ad15c23a2ca900573dc4f426ab6d66e0297758130f32ee9e666` |
| `higgs/train.cd` | `5e74d6ea26fa9ede559bea2b46ed080705f8a4f6cbfd28ea099788d1cb8411f0` |

### cloudness_small-multiclass

```sh
catboost fit --learn-set /opt/catboost-reference/src/catboost/pytest/data/cloudness_small/train_small --column-description /opt/catboost-reference/src/catboost/pytest/data/cloudness_small/train.cd --loss-function MultiClass --iterations 20 --random-seed 0 -T 1 --task-type CPU --model-format CatboostBinary,Json --model-file model --train-dir train
catboost calc --model-file train/model.bin --input-path /opt/catboost-reference/src/catboost/pytest/data/cloudness_small/test_small --column-description /opt/catboost-reference/src/catboost/pytest/data/cloudness_small/train.cd -T 1 --prediction-type RawFormulaVal,Probability,Class --output-path predictions.tsv
```

| Файл | SHA-256 |
|---|---|
| `cloudness_small/train_small` | `1c2e9bb86d6b45502c611d1c4e4ace68594d594e72e4eaa5c6ae78c112a4d868` |
| `cloudness_small/test_small` | `045fe3c12cffdb2fa0e49f88f9a594fd2b0c0bfbe65bc209b8d3c5c9815f8a6f` |
| `cloudness_small/train.cd` | `c340a40c4b65520783656e63ce58a58affc145145a9e77d525e9e4f17bd26c02` |

### querywise-queryrmse

```sh
catboost fit --learn-set /opt/catboost-reference/src/catboost/pytest/data/querywise/train --column-description /opt/catboost-reference/src/catboost/pytest/data/querywise/train.cd --loss-function QueryRMSE --iterations 20 --random-seed 0 -T 1 --task-type CPU --model-format CatboostBinary,Json --model-file model --train-dir train
catboost calc --model-file train/model.bin --input-path /opt/catboost-reference/src/catboost/pytest/data/querywise/test --column-description /opt/catboost-reference/src/catboost/pytest/data/querywise/train.cd -T 1 --prediction-type RawFormulaVal --output-path predictions.tsv
```

| Файл | SHA-256 |
|---|---|
| `querywise/train` | `545a687611fdd52b3db01b811da2142d06266c3c462c8a58461b8087d72a5e98` |
| `querywise/test` | `66dfcc21b9bf915d9aa3f2201079e52254f8257437514418bba4ab29c4faedf6` |
| `querywise/train.cd` | `38ec72ec0a4de644ebb54cf317ad7255e0aceb89b8022263874abb46304c7838` |

### querywise-yetirank

```sh
catboost fit --learn-set /opt/catboost-reference/src/catboost/pytest/data/querywise/train --column-description /opt/catboost-reference/src/catboost/pytest/data/querywise/train.cd --loss-function YetiRank --iterations 20 --random-seed 0 -T 1 --task-type CPU --model-format CatboostBinary,Json --model-file model --train-dir train
catboost calc --model-file train/model.bin --input-path /opt/catboost-reference/src/catboost/pytest/data/querywise/test --column-description /opt/catboost-reference/src/catboost/pytest/data/querywise/train.cd -T 1 --prediction-type RawFormulaVal --output-path predictions.tsv
```

| Файл | SHA-256 |
|---|---|
| `querywise/train` | `545a687611fdd52b3db01b811da2142d06266c3c462c8a58461b8087d72a5e98` |
| `querywise/test` | `66dfcc21b9bf915d9aa3f2201079e52254f8257437514418bba4ab29c4faedf6` |
| `querywise/train.cd` | `38ec72ec0a4de644ebb54cf317ad7255e0aceb89b8022263874abb46304c7838` |
