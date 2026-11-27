"""从 v8/control.cpp 派生单变量实验（全部只改一处；对照组永不被覆盖）。

x2 覆盖率项减半：让"看起来还行"的镖更容易被接受
x3 出手距离放宽 1000mm
x4 单挑理想距离 4600 -> 5200
x5 单挑也吃塌陷策略场（v7 里 strategy_field 只在四人局生效）
x6 只在接近塌陷（cstart-60）之后吃策略场
"""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
V8 = HERE.parent
base = (V8 / "control.cpp").read_text(encoding="utf-8")


def emit(name, old, new):
    assert base.count(old) == 1, name
    (V8 / name).write_text(base.replace(old, new), encoding="utf-8")


emit("x2_coverage_half.cpp",
     "            if (o.n == 2 && c.first.act == A_THROW) score += coverage_value(g, c);\n",
     "            if (o.n == 2 && c.first.act == A_THROW) score += coverage_value(g, c) / 2;\n")

emit("x3_range_wide.cpp",
     "            i64 throw_range = (difficulty >= 2 && o.n > 2) ? 2500 : (difficulty ? 4500 : 5200);\n",
     "            i64 throw_range = (difficulty >= 2 && o.n > 2) ? 2500 : (difficulty ? 5500 : 6200);\n")

emit("x4_range_far.cpp",
     "                i64 ideal = g.n == 2 ? 4600 : (their_armed ? 4300 : 3400) + (g.t < 60 ? 800 : 0);\n",
     "                i64 ideal = g.n == 2 ? 5200 : (their_armed ? 4300 : 3400) + (g.t < 60 ? 800 : 0);\n")

emit("x5_duel_strategy.cpp",
     """                if (g.n > 2) value += strategy_field[id];
""",
     """                if (strategy_field.size() == size_t(info().M().nx * info().M().ny))
                    value += strategy_field[id];
""")

emit("x6_late_strategy.cpp",
     """                if (g.n > 2) value += strategy_field[id];
""",
     """                if (g.n > 2 || g.t > info().cfg.cstart() - 60) value += strategy_field[id];
""")
print("ok")
