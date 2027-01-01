# 标准结构模板库（molecules）

这里的 JSON 是系统动力学里最常用的几种标准结构（molecule）：存量-流量单元、一阶负反馈、S 形扩散、
库存调节和三阶延迟。结构与术语对应 Vensim 的 Model > Molecule 概念和 Sterman《Business Dynamics》
中的经典结构；每个文件的 `source` 字段写明文献出处，参数表（默认值、单位、含义）随文件发布。

| 文件 | 结构 | 出处 |
| --- | --- | --- |
| [first_order_decay.json](first_order_decay.json) | 一阶衰减（单存量 + 平衡回路） | Sterman (2000) 第 8 章 |
| [s_shaped_diffusion.json](s_shaped_diffusion.json) | S 形扩散（Bass 式口碑 + 市场耗尽） | Sterman (2000) 第 9 章；Bass (1969) |
| [inventory_control.json](inventory_control.json) | 库存调节（目标跟踪 + 出库） | Sterman (2000) 第 17 章 |
| [third_order_delay.json](third_order_delay.json) | 三阶延迟管道（DELAY3 等价） | Sterman (2000) 第 11 章 |

## 用法

1. **目标驱动流程**：`goal` 规格里写

   ```json
   "model": {"molecule": "s_shaped_diffusion", "parameters": {"接触率": 0.25}, "time": {"final": 36}}
   ```

   `goal` 会按 `parameters` 覆盖默认值、按 `time` 覆盖时间范围并生成建模 JSON，再调用 `build` 排版。
2. **手工复制**：把对应 JSON 复制到建模 JSON 里改参数，或用 `build` 直接调用 `goal` 的模板展开逻辑
   （`python -c "from goal import instantiate_molecule, ..."`）。
3. 模板里的 `{{参数名}}` 会被 `parameters` 的取值替换；未写的参数用 `default` 值。

这些模板只提供结构与默认参数，不代表具体研究问题的取值；实际参数要来自当前任务资料。
