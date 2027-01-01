# Adapted from Fang's Apache-2.0 exact action graph verifier; see
# packages/atuin-native-migrations/LICENSE-FANG-FIXTURE.
"""Hosted-only exact root scoped record repository proof and native fixture graph."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

def indexed(items):
    result = {}
    for item in items:
        identifier = int(item["id"])
        if identifier in result:
            raise AssertionError("duplicate graph identifier")
        result[identifier] = item
    return result


def expand_args(action):
    params = {}
    for item in action.get("paramFiles", []):
        name = item["execPath"]
        if name in params:
            raise AssertionError("duplicate action parameter file")
        params[name] = item["arguments"]

    def expand(arguments, active):
        for arg in arguments:
            if arg.startswith("@"):
                name = arg[1:]
                if name not in params or name in active:
                    raise AssertionError("unresolved or cyclic action parameter file")
                yield from expand(params[name], active | {name})
            else:
                yield arg
    return list(expand(action["arguments"], set()))


# All claims use the same configured root, not merely a basename in an
# arbitrary dependency. The plain harness consumes the linked test theorem;
# the real backend fixture consumes shared typing and its own theorem.
CLAIMS = {
    "atuin_postgres_records.theorem": ("//:atuin_postgres_records", "RattleTheorem", "theorem", "atuin_postgres_records", False),
    "atuin_postgres_records.tests.theorem": ("//:atuin_postgres_records.tests", "RattleTheorem", "theorem", "atuin_postgres_records", True),
    "atuin_postgres_records.tests.linked-theorem": ("//:atuin_postgres_records.tests", "RattleTheorem", "theorem", "atuin_postgres_records", True),
    "atuin_postgres_records.typing": ("//:atuin_postgres_records", "RattleTyping", "typing", "atuin_postgres_records", False),
    "read_test_harness.theorem": ("//:read_test_harness", "RattleTheorem",
                                     "theorem", "read_test_harness", False),
    "read_test_harness.verdict": ("//:read_test_harness", "RattleVerdict",
                                     "verdict", "read_test_harness", False),
    "atuin_postgres_records.tests.contracts": ("//:atuin_postgres_records.tests", "RattleContracts", "contracts", "atuin_postgres_records", True),
    "read_fixture.theorem": ("//:read_fixture", "RattleTheorem", "theorem", "read_fixture", False),
    "read_fixture.verdict": ("//:read_fixture", "RattleVerdict", "verdict", "read_fixture", False),
    "atuin_postgres_records.contracts": ("//:atuin_postgres_records", "RattleContracts", "contracts", "atuin_postgres_records", False),
    "write_fixture.theorem": ("//:write_fixture", "RattleTheorem", "theorem", "write_fixture", False),
    "write_fixture.verdict": ("//:write_fixture", "RattleVerdict", "verdict", "write_fixture", False),
    "reset_fixture.theorem": ("//:reset_fixture", "RattleTheorem", "theorem", "reset_fixture", False),
    "reset_fixture.verdict": ("//:reset_fixture", "RattleVerdict", "verdict", "reset_fixture", False),
    "prepared_consumer.theorem": ("//:prepared_consumer", "RattleTheorem", "theorem", "prepared_consumer", False),
    "prepared_consumer.verdict": ("//:prepared_consumer", "RattleVerdict", "verdict", "prepared_consumer", False),
}


# Pinned direct source interfaces from actual record reader BUILD targets,
# _defaults and _harness. Typing consumes every transitive contract but
# no direct source interface. All selected proof roles have const_eval=False.
FIXTURE_SOURCES = {
    "read_fixture": ("tests/backend.rt",),
    "write_fixture": ("tests/write_backend.rt", "tests/scoped_observer.rt"),
    "reset_fixture": ("tests/reset_backend.rt", "tests/scoped_observer.rt"),
    "prepared_consumer": ("tests/prepared_consumer.rt",),
}
FIXTURES = tuple(FIXTURE_SOURCES)
PROOF_FIXTURES = ("read_fixture", "write_fixture", "reset_fixture")

PINNED_BODY_SOURCES = {
    "core": (
        "src/algebra.rt",
        "src/alloc.rt",
        "src/alloc/allocator.rt",
        "src/alloc/layout.rt",
        "src/alloc/zeros.rt",
        "src/any.rt",
        "src/any/name.rt",
        "src/any/outline.rt",
        "src/any/spelling.rt",
        "src/any/unknown.rt",
        "src/array.rt",
        "src/array/cloning.rt",
        "src/array/iter.rt",
        "src/array/steps.rt",
        "src/array/traits.rt",
        "src/array/tuples.rt",
        "src/cell.rt",
        "src/cell/keyed_cell.rt",
        "src/cell/lazy_cell.rt",
        "src/cell/once_cell.rt",
        "src/cell/plain_cell.rt",
        "src/cell/ref_cell.rt",
        "src/cell/ref_cell/object.rt",
        "src/cell/traits.rt",
        "src/char.rt",
        "src/char/ascii.rt",
        "src/char/convert.rt",
        "src/char/escape.rt",
        "src/char/escape/ascii.rt",
        "src/char/unicode.rt",
        "src/char/utf16.rt",
        "src/clone.rt",
        "src/cmp.rt",
        "src/cmp/blocks.rt",
        "src/cmp/empty.rt",
        "src/cmp/extremes.rt",
        "src/cmp/pointers.rt",
        "src/cmp/scalars.rt",
        "src/cmp/unique.rt",
        "src/convert.rt",
        "src/convert/fallible.rt",
        "src/convert/references.rt",
        "src/convert/references/objects.rt",
        "src/default.rt",
        "src/ffi.rt",
        "src/ffi/function.rt",
        "src/future.rt",
        "src/future/references.rt",
        "src/future/sources.rt",
        "src/hash.rt",
        "src/hash/build.rt",
        "src/hash/fold.rt",
        "src/hash/hasher.rt",
        "src/hash/sip.rt",
        "src/hint.rt",
        "src/intrinsics.rt",
        "src/iter.rt",
        "src/iter/accumulate.rt",
        "src/iter/collect.rt",
        "src/iter/counting.rt",
        "src/iter/ending.rt",
        "src/iter/extremes.rt",
        "src/iter/fallible.rt",
        "src/iter/filtering.rt",
        "src/iter/fused.rt",
        "src/iter/hints.rt",
        "src/iter/iterator.rt",
        "src/iter/joining.rt",
        "src/iter/mapping.rt",
        "src/iter/order.rt",
        "src/iter/parts.rt",
        "src/iter/sources.rt",
        "src/iter/step.rt",
        "src/iter/step/integers.rt",
        "src/iter/tally.rt",
        "src/iter/traits.rt",
        "src/iter/until.rt",
        "src/lang.rt",
        "src/lang/rust.rt",
        "src/lang/rust/blocks.rt",
        "src/lang/rust/bounds.rt",
        "src/lang/rust/functions.rt",
        "src/lang/rust/impls.rt",
        "src/lang/rust/integers.rt",
        "src/lang/rust/iterators.rt",
        "src/lang/rust/ranges.rt",
        "src/lang/rust/slices.rt",
        "src/lang/rust/traits.rt",
        "src/lib.rt",
        "src/macros.rt",
        "src/marker.rt",
        "src/mem.rt",
        "src/mem/bytes.rt",
        "src/mem/discriminant.rt",
        "src/mem/manually_drop.rt",
        "src/mem/maybe_uninit.rt",
        "src/mem/swapping.rt",
        "src/mem/unproved.rt",
        "src/num.rt",
        "src/num/bits.rt",
        "src/num/bytes.rt",
        "src/num/casts.rt",
        "src/num/constants.rt",
        "src/num/counting.rt",
        "src/num/direct.rt",
        "src/num/elementary.rt",
        "src/num/elementary/arc.rt",
        "src/num/elementary/common.rt",
        "src/num/elementary/double.rt",
        "src/num/elementary/exact.rt",
        "src/num/elementary/exp.rt",
        "src/num/elementary/faithful.rt",
        "src/num/elementary/faithful/exp.rt",
        "src/num/elementary/faithful/fitted.rt",
        "src/num/elementary/faithful/log.rt",
        "src/num/elementary/faithful/power.rt",
        "src/num/elementary/faithful/tanh.rt",
        "src/num/elementary/faithful/trig.rt",
        "src/num/elementary/faithful/vector.rt",
        "src/num/elementary/lanes.rt",
        "src/num/elementary/lanes/edges.rt",
        "src/num/elementary/lanes/estimates.rt",
        "src/num/elementary/lanes/estimates/angles.rt",
        "src/num/elementary/lanes/estimates/exp.rt",
        "src/num/elementary/lanes/estimates/log.rt",
        "src/num/elementary/lanes/exp.rt",
        "src/num/elementary/lanes/floats.rt",
        "src/num/elementary/lanes/four.rt",
        "src/num/elementary/lanes/log.rt",
        "src/num/elementary/lanes/pairs.rt",
        "src/num/elementary/lanes/trig.rt",
        "src/num/elementary/lanes/two.rt",
        "src/num/elementary/lanes/usual.rt",
        "src/num/elementary/lanes/waves.rt",
        "src/num/elementary/lanes/wide.rt",
        "src/num/elementary/log.rt",
        "src/num/elementary/narrow.rt",
        "src/num/elementary/narrow/arc.rt",
        "src/num/elementary/narrow/cube.rt",
        "src/num/elementary/narrow/exp.rt",
        "src/num/elementary/narrow/log.rt",
        "src/num/elementary/narrow/octave.rt",
        "src/num/elementary/narrow/power.rt",
        "src/num/elementary/narrow/refined.rt",
        "src/num/elementary/narrow/trig.rt",
        "src/num/elementary/nearest.rt",
        "src/num/elementary/nearest/angle.rt",
        "src/num/elementary/nearest/arc.rt",
        "src/num/elementary/nearest/curve.rt",
        "src/num/elementary/nearest/estimate.rt",
        "src/num/elementary/nearest/limbs.rt",
        "src/num/elementary/nearest/marks.rt",
        "src/num/elementary/nearest/refined.rt",
        "src/num/elementary/nearest/refined/compare.rt",
        "src/num/elementary/nearest/refined/estimate.rt",
        "src/num/elementary/nearest/refined/far.rt",
        "src/num/elementary/nearest/refined/fraction.rt",
        "src/num/elementary/nearest/refined/gap.rt",
        "src/num/elementary/nearest/refined/last.rt",
        "src/num/elementary/nearest/refined/narrow.rt",
        "src/num/elementary/nearest/refined/scaled.rt",
        "src/num/elementary/nearest/refined/search.rt",
        "src/num/elementary/nearest/roots.rt",
        "src/num/elementary/nearest/rough.rt",
        "src/num/elementary/nearest/search.rt",
        "src/num/elementary/nearest/series.rt",
        "src/num/elementary/nearest/sines.rt",
        "src/num/elementary/nearest/unwind.rt",
        "src/num/elementary/power.rt",
        "src/num/elementary/powi.rt",
        "src/num/elementary/quarter_turns.rt",
        "src/num/elementary/roots.rt",
        "src/num/elementary/tables.rt",
        "src/num/elementary/tables/angles.rt",
        "src/num/elementary/tables/arc.rt",
        "src/num/elementary/tables/cube.rt",
        "src/num/elementary/tables/exp.rt",
        "src/num/elementary/tables/log.rt",
        "src/num/elementary/tables/narrow_exp.rt",
        "src/num/elementary/tables/narrow_log.rt",
        "src/num/elementary/tables/narrow_power.rt",
        "src/num/elementary/tables/sine.rt",
        "src/num/elementary/trig.rt",
        "src/num/endian.rt",
        "src/num/float_parts.rt",
        "src/num/float_values.rt",
        "src/num/floats.rt",
        "src/num/limits.rt",
        "src/num/long.rt",
        "src/num/maybe_nan.rt",
        "src/num/nonzero.rt",
        "src/num/nonzero/casts.rt",
        "src/num/nonzero/signed.rt",
        "src/num/nonzero/unions.rt",
        "src/num/nonzero/unsigned.rt",
        "src/num/overflow.rt",
        "src/num/partial.rt",
        "src/num/primitive.rt",
        "src/num/remainder.rt",
        "src/num/signed.rt",
        "src/num/signed/arithmetic.rt",
        "src/num/signed/dividing.rt",
        "src/num/signed/mixed.rt",
        "src/num/signed/ones.rt",
        "src/num/signed/powers.rt",
        "src/num/signed/shifts.rt",
        "src/num/signed/signs.rt",
        "src/num/signed/unchecked.rt",
        "src/num/signed/within.rt",
        "src/num/unsigned.rt",
        "src/num/unsigned/arithmetic.rt",
        "src/num/unsigned/carrying.rt",
        "src/num/unsigned/dividing.rt",
        "src/num/unsigned/logarithms.rt",
        "src/num/unsigned/mixed.rt",
        "src/num/unsigned/ones.rt",
        "src/num/unsigned/places.rt",
        "src/num/unsigned/powers.rt",
        "src/num/unsigned/roots.rt",
        "src/num/unsigned/shifts.rt",
        "src/num/unsigned/unchecked.rt",
        "src/num/wide.rt",
        "src/num/wrappers.rt",
        "src/num/wrappers/borrowed.rt",
        "src/num/wrappers/methods.rt",
        "src/object.rt",
        "src/object/calls.rt",
        "src/object/guard.rt",
        "src/object/hidden.rt",
        "src/object/shim.rt",
        "src/object/tail.rt",
        "src/object/tail/cells.rt",
        "src/operations.rt",
        "src/ops.rt",
        "src/ops/add.rt",
        "src/ops/assign.rt",
        "src/ops/bits.rt",
        "src/ops/borrowed.rt",
        "src/ops/borrowed_bits.rt",
        "src/ops/bounds.rt",
        "src/ops/div.rt",
        "src/ops/flow.rt",
        "src/ops/forwarded.rt",
        "src/ops/index.rt",
        "src/ops/mul.rt",
        "src/ops/neg.rt",
        "src/ops/range.rt",
        "src/ops/rem.rt",
        "src/ops/shl.rt",
        "src/ops/shr.rt",
        "src/ops/sub.rt",
        "src/option.rt",
        "src/option/combine.rt",
        "src/option/deref.rt",
        "src/option/edit.rt",
        "src/option/expect.rt",
        "src/option/iter.rt",
        "src/option/slices.rt",
        "src/option/unchecked.rt",
        "src/panicking.rt",
        "src/patterns.rt",
        "src/prelude.rt",
        "src/process.rt",
        "src/ptr.rt",
        "src/ptr/accesses.rt",
        "src/ptr/addresses.rt",
        "src/ptr/bytes.rt",
        "src/ptr/casts.rt",
        "src/ptr/functions.rt",
        "src/ptr/non_null.rt",
        "src/ptr/references.rt",
        "src/ptr/unaligned.rt",
        "src/result.rt",
        "src/simd.rt",
        "src/simd/aliases.rt",
        "src/simd/assign.rt",
        "src/simd/blocks.rt",
        "src/simd/bytes.rt",
        "src/simd/casts.rt",
        "src/simd/cmp.rt",
        "src/simd/division.rt",
        "src/simd/elementary.rt",
        "src/simd/exact.rt",
        "src/simd/floats.rt",
        "src/simd/integers.rt",
        "src/simd/lanes.rt",
        "src/simd/mask.rt",
        "src/simd/memory.rt",
        "src/simd/moves.rt",
        "src/simd/num.rt",
        "src/simd/prelude.rt",
        "src/simd/shuffles.rt",
        "src/simd/vector.rt",
        "src/simd/views.rt",
        "src/slice.rt",
        "src/slice/arrays.rt",
        "src/slice/ascii.rt",
        "src/slice/ascii/runs.rt",
        "src/slice/back_chunks.rt",
        "src/slice/boundaries.rt",
        "src/slice/bounds.rt",
        "src/slice/comparing.rt",
        "src/slice/copying.rt",
        "src/slice/disjoint.rt",
        "src/slice/disjoint/keeping.rt",
        "src/slice/disjoint/lender.rt",
        "src/slice/disjoint/pairs.rt",
        "src/slice/disjoint/unproved.rt",
        "src/slice/edit.rt",
        "src/slice/ends.rt",
        "src/slice/index.rt",
        "src/slice/iter.rt",
        "src/slice/loading.rt",
        "src/slice/moves.rt",
        "src/slice/nested.rt",
        "src/slice/parts.rt",
        "src/slice/patterns.rt",
        "src/slice/picking.rt",
        "src/slice/places.rt",
        "src/slice/search.rt",
        "src/slice/shrinking.rt",
        "src/slice/slots.rt",
        "src/slice/sort.rt",
        "src/slice/sort/heap.rt",
        "src/slice/sort/insertion.rt",
        "src/slice/sort/merge.rt",
        "src/slice/sort/network.rt",
        "src/slice/sort/order.rt",
        "src/slice/sort/pivot.rt",
        "src/slice/sort/stable.rt",
        "src/slice/sort/unstable.rt",
        "src/slice/sortedness.rt",
        "src/slice/split.rt",
        "src/slice/split_mut.rt",
        "src/slice/traits.rt",
        "src/slice/views.rt",
        "src/slice/words.rt",
        "src/slot.rt",
        "src/str.rt",
        "src/str/chars.rt",
        "src/str/edges.rt",
        "src/str/encodings.rt",
        "src/str/ends.rt",
        "src/str/index.rt",
        "src/str/last_byte.rt",
        "src/str/lines.rt",
        "src/str/parse.rt",
        "src/str/parse/radix.rt",
        "src/str/parse/radix/wide.rt",
        "src/str/parse_bool.rt",
        "src/str/parse_float.rt",
        "src/str/parse_float/estimate.rt",
        "src/str/parse_float/exact.rt",
        "src/str/parse_float/format.rt",
        "src/str/parse_float/natural.rt",
        "src/str/parse_float/numeral.rt",
        "src/str/parse_float/powers.rt",
        "src/str/parse_float/tie.rt",
        "src/str/parts.rt",
        "src/str/parts/reverse.rt",
        "src/str/pattern.rt",
        "src/str/print_float.rt",
        "src/str/print_float/rounded.rt",
        "src/str/print_float/scaled.rt",
        "src/str/scanning.rt",
        "src/str/search.rt",
        "src/str/split.rt",
        "src/str/traits.rt",
        "src/str/utf8.rt",
        "src/str/utf8/automaton.rt",
        "src/str/whitespace.rt",
        "src/sync.rt",
        "src/sync/atomic.rt",
        "src/sync/atomic/plain.rt",
        "src/sync/atomic/updates.rt",
        "src/sync/keyed_once.rt",
        "src/sync/set_once.rt",
        "src/sync/take_once.rt",
        "src/task.rt",
        "src/task/handle.rt",
        "src/third_party.rt",
        "src/third_party/bisection.rt",
        "src/third_party/bisection/COPYRIGHT",
        "src/third_party/bisection/LICENSE-APACHE",
        "src/third_party/bisection/LICENSE-MIT",
        "src/third_party/bisection/loops.rt",
        "src/third_party/memchr.rt",
        "src/third_party/memchr/COPYING",
        "src/third_party/memchr/LICENSE-MIT",
        "src/third_party/memchr/UNLICENSE",
        "src/third_party/memchr/two_way.rt",
        "src/third_party/unicode.rt",
        "src/third_party/unicode/LICENSE",
        "src/third_party/unicode/marks.rt",
        "src/third_party/unicode/properties.rt",
        "src/third_party/unicode/tables.rt",
        "src/time.rt",
        "src/time/floats.rt",
        "src/time/operators.rt",
        "src/time/seconds.rt",
        "src/tuple.rt",
    ),
    "os": (
        "src/intrinsics.rt",
        "src/lib.rt",
        "src/lock.rt",
        "src/lock/queue.rt",
        "src/lock/word.rt",
        "src/semaphore.rt",
        "src/semaphore/count.rt",
        "src/thread_local.rt",
    ),
    "access": (
        "src/lib.rt",
    ),
    "global": (
        "src/lib.rt",
    ),
    "alloc": (
        "src/alloc.rt",
        "src/alloc/by_layout.rt",
        "src/alloc/program.rt",
        "src/alloc/unproved.rt",
        "src/boxed.rt",
        "src/boxed/slice.rt",
        "src/boxed/text.rt",
        "src/intrinsics.rt",
        "src/lang.rt",
        "src/lang/rust.rt",
        "src/lang/rust/equality.rt",
        "src/lib.rt",
        "src/object.rt",
        "src/object/calls.rt",
        "src/object/iterators.rt",
        "src/object/unproved.rt",
        "src/pin.rt",
        "src/pin/futures.rt",
        "src/pin/object.rt",
        "src/slot.rt",
        "src/vec.rt",
        "src/vec/block.rt",
        "src/vec/bounds.rt",
        "src/vec/buffer.rt",
        "src/vec/copying.rt",
        "src/vec/drain.rt",
        "src/vec/editing.rt",
        "src/vec/extending.rt",
        "src/vec/fallible.rt",
        "src/vec/gap.rt",
        "src/vec/growing.rt",
        "src/vec/into_iter.rt",
        "src/vec/literal.rt",
        "src/vec/raw_parts.rt",
        "src/vec/removing.rt",
        "src/vec/replacing.rt",
        "src/vec/shifting.rt",
        "src/vec/slots.rt",
        "src/vec/unproved.rt",
        "src/vec/zeroed.rt",
    ),
    "heap": (
        "src/abandoned.rt",
        "src/abandoned/visits.rt",
        "src/alloc.rt",
        "src/alloc/extending.rt",
        "src/alloc/growing.rt",
        "src/alloc/kept.rt",
        "src/alloc/lent.rt",
        "src/hints.rt",
        "src/lent.rt",
        "src/lib.rt",
        "src/local.rt",
        "src/local/ending.rt",
        "src/local/finding.rt",
        "src/local/zeros.rt",
        "src/mapping.rt",
        "src/page.rt",
        "src/page/remote.rt",
        "src/page/word.rt",
        "src/queue.rt",
        "src/recent.rt",
        "src/run.rt",
        "src/segment.rt",
        "src/segment/lending.rt",
        "src/shared.rt",
        "src/size.rt",
        "src/slots.rt",
        "src/stack.rt",
        "src/vacant.rt",
    ),
    "std": (
        "src/alloc.rt",
        "src/any.rt",
        "src/backtrace.rt",
        "src/borrow.rt",
        "src/borrow/cow.rt",
        "src/boxed.rt",
        "src/collections.rt",
        "src/collections/binary_heap.rt",
        "src/collections/binary_heap/drain.rt",
        "src/collections/binary_heap/methods.rt",
        "src/collections/binary_heap/sifting.rt",
        "src/collections/btree_map.rt",
        "src/collections/btree_map/block.rt",
        "src/collections/btree_map/building.rt",
        "src/collections/btree_map/by_key.rt",
        "src/collections/btree_map/by_position.rt",
        "src/collections/btree_map/cloning.rt",
        "src/collections/btree_map/edges.rt",
        "src/collections/btree_map/editing.rt",
        "src/collections/btree_map/entry.rt",
        "src/collections/btree_map/equality.rt",
        "src/collections/btree_map/extracting.rt",
        "src/collections/btree_map/fallible.rt",
        "src/collections/btree_map/iter.rt",
        "src/collections/btree_map/key_range.rt",
        "src/collections/btree_map/leaves.rt",
        "src/collections/btree_map/lending.rt",
        "src/collections/btree_map/merging.rt",
        "src/collections/btree_map/methods.rt",
        "src/collections/btree_map/node.rt",
        "src/collections/btree_map/position.rt",
        "src/collections/btree_map/ranges.rt",
        "src/collections/btree_map/raw.rt",
        "src/collections/btree_map/raw_entry.rt",
        "src/collections/btree_map/room.rt",
        "src/collections/btree_map/row.rt",
        "src/collections/btree_map/runs.rt",
        "src/collections/btree_map/search.rt",
        "src/collections/btree_map/shifting.rt",
        "src/collections/btree_map/sifting.rt",
        "src/collections/btree_map/sorted.rt",
        "src/collections/btree_map/walks.rt",
        "src/collections/btree_set.rt",
        "src/collections/btree_set/merge.rt",
        "src/collections/btree_set/methods.rt",
        "src/collections/focus.rt",
        "src/collections/halves.rt",
        "src/collections/hash_key.rt",
        "src/collections/hash_map.rt",
        "src/collections/hash_map/by_position.rt",
        "src/collections/hash_map/cloning.rt",
        "src/collections/hash_map/disjoint.rt",
        "src/collections/hash_map/entry.rt",
        "src/collections/hash_map/equality.rt",
        "src/collections/hash_map/growing.rt",
        "src/collections/hash_map/iter.rt",
        "src/collections/hash_map/lawful.rt",
        "src/collections/hash_map/lent.rt",
        "src/collections/hash_map/loose.rt",
        "src/collections/hash_map/map.rt",
        "src/collections/hash_map/methods.rt",
        "src/collections/hash_map/random_state.rt",
        "src/collections/hash_map/remains.rt",
        "src/collections/hash_map/sifting.rt",
        "src/collections/hash_map/slots.rt",
        "src/collections/hash_set.rt",
        "src/collections/hash_set/methods.rt",
        "src/collections/hash_table.rt",
        "src/collections/hash_table/block.rt",
        "src/collections/hash_table/cursor.rt",
        "src/collections/hash_table/growing.rt",
        "src/collections/hash_table/headed.rt",
        "src/collections/hash_table/probe.rt",
        "src/collections/hash_table/window.rt",
        "src/collections/linked_list.rt",
        "src/collections/linked_list/blocks.rt",
        "src/collections/linked_list/extracting.rt",
        "src/collections/linked_list/iter.rt",
        "src/collections/linked_list/traits.rt",
        "src/collections/ord_key.rt",
        "src/collections/set_operations.rt",
        "src/collections/vec_deque.rt",
        "src/collections/vec_deque/capacity.rt",
        "src/collections/vec_deque/drain.rt",
        "src/collections/vec_deque/editing.rt",
        "src/collections/vec_deque/extending.rt",
        "src/collections/vec_deque/iter.rt",
        "src/collections/vec_deque/ring.rt",
        "src/collections/vec_deque/search.rt",
        "src/env.rt",
        "src/env/strings.rt",
        "src/error.rt",
        "src/error/unproved.rt",
        "src/ffi.rt",
        "src/ffi/c_string.rt",
        "src/ffi/os_string.rt",
        "src/ffi/views.rt",
        "src/fmt.rt",
        "src/fmt/builders.rt",
        "src/fmt/derived.rt",
        "src/fmt/duration.rt",
        "src/fmt/eager.rt",
        "src/fmt/errors.rt",
        "src/fmt/float.rt",
        "src/fmt/float/plain.rt",
        "src/fmt/formatter.rt",
        "src/fmt/functions.rt",
        "src/fmt/integer.rt",
        "src/fmt/integer/exponent.rt",
        "src/fmt/integer/wide.rt",
        "src/fmt/iterators.rt",
        "src/fmt/numbers.rt",
        "src/fmt/packed.rt",
        "src/fmt/pieces.rt",
        "src/fmt/pointers.rt",
        "src/fmt/printing.rt",
        "src/fmt/quoted.rt",
        "src/fmt/slices.rt",
        "src/fmt/targets.rt",
        "src/fmt/text.rt",
        "src/fmt/values.rt",
        "src/fmt/wrappers.rt",
        "src/fs.rt",
        "src/fs/arguments.rt",
        "src/fs/attributes.rt",
        "src/fs/control.rt",
        "src/fs/create.rt",
        "src/fs/directory.rt",
        "src/fs/extended.rt",
        "src/fs/file.rt",
        "src/fs/file/access.rt",
        "src/fs/file/calls.rt",
        "src/fs/file/offsets.rt",
        "src/fs/file/other_calls.rt",
        "src/fs/file/permits.rt",
        "src/fs/file/shared.rt",
        "src/fs/links.rt",
        "src/fs/logged.rt",
        "src/fs/logged/stream.rt",
        "src/fs/logged/stream/access.rt",
        "src/fs/metadata.rt",
        "src/fs/options.rt",
        "src/fs/ownership.rt",
        "src/fs/path.rt",
        "src/fs/remove.rt",
        "src/fs/rename.rt",
        "src/fs/status.rt",
        "src/fs/system.rt",
        "src/fs/times.rt",
        "src/fs/tree.rt",
        "src/fs/working.rt",
        "src/guard.rt",
        "src/intrinsics.rt",
        "src/io.rt",
        "src/io/adapters.rt",
        "src/io/buf_read.rt",
        "src/io/buf_reader.rt",
        "src/io/buf_writer.rt",
        "src/io/cursor.rt",
        "src/io/error.rt",
        "src/io/error_kind.rt",
        "src/io/filling.rt",
        "src/io/input.rt",
        "src/io/messages.rt",
        "src/io/output.rt",
        "src/io/pipe.rt",
        "src/io/read.rt",
        "src/io/seek.rt",
        "src/io/session.rt",
        "src/io/shared_stream.rt",
        "src/io/streams.rt",
        "src/io/terminal.rt",
        "src/io/text.rt",
        "src/io/to_end.rt",
        "src/io/util.rt",
        "src/io/vectored.rt",
        "src/io/vectored/lists.rt",
        "src/io/vectored/slices.rt",
        "src/lang.rt",
        "src/lang/rust.rt",
        "src/lang/rust/borrow.rt",
        "src/lang/rust/by_name.rt",
        "src/lang/rust/collections.rt",
        "src/lang/rust/collections/binary_heap.rt",
        "src/lang/rust/collections/btree_map.rt",
        "src/lang/rust/collections/btree_set.rt",
        "src/lang/rust/collections/extremes.rt",
        "src/lang/rust/collections/hash_map.rt",
        "src/lang/rust/collections/hash_set.rt",
        "src/lang/rust/collections/queries.rt",
        "src/lang/rust/collections/set_operations.rt",
        "src/lang/rust/halves.rt",
        "src/lang/rust/lists.rt",
        "src/lang/rust/mixed.rt",
        "src/lang/rust/queues.rt",
        "src/lang/rust/sync.rt",
        "src/lang/rust/sync/condvar.rt",
        "src/lang/rust/sync/errors.rt",
        "src/lang/rust/sync/mpsc.rt",
        "src/lang/rust/sync/mpsc/channel.rt",
        "src/lang/rust/sync/mpsc/errors.rt",
        "src/lang/rust/sync/mpsc/signal.rt",
        "src/lang/rust/sync/mutex.rt",
        "src/lang/rust/sync/mutex/object.rt",
        "src/lang/rust/sync/rw_lock.rt",
        "src/lang/rust/sync/rw_lock/object.rt",
        "src/lang/rust/thread.rt",
        "src/lib.rt",
        "src/macros.rt",
        "src/net.rt",
        "src/net/dns.rt",
        "src/net/dns/exchange.rt",
        "src/net/dns/message.rt",
        "src/net/dns/settings.rt",
        "src/net/encoding.rt",
        "src/net/ip.rt",
        "src/net/ipv4.rt",
        "src/net/ipv6.rt",
        "src/net/lookup.rt",
        "src/net/parse.rt",
        "src/net/show.rt",
        "src/net/socket.rt",
        "src/net/socket/address.rt",
        "src/net/socket/options.rt",
        "src/net/socket_addr.rt",
        "src/net/tcp.rt",
        "src/net/udp.rt",
        "src/net/unaligned.rt",
        "src/object.rt",
        "src/object/cells.rt",
        "src/object/streams.rt",
        "src/object/text.rt",
        "src/object/unproved.rt",
        "src/os.rt",
        "src/os/fd.rt",
        "src/os/fd/files.rt",
        "src/os/fd/owned.rt",
        "src/os/linux.rt",
        "src/os/linux/fs.rt",
        "src/os/linux/net.rt",
        "src/os/raw.rt",
        "src/os/unix.rt",
        "src/os/unix/net.rt",
        "src/os/unix/net/address.rt",
        "src/panic.rt",
        "src/panic/hook.rt",
        "src/panic/location.rt",
        "src/path.rt",
        "src/path/boxed.rt",
        "src/path/buffer.rt",
        "src/path/components.rt",
        "src/path/cow.rt",
        "src/path/key.rt",
        "src/path/queries.rt",
        "src/path/shared.rt",
        "src/pin.rt",
        "src/prelude.rt",
        "src/process.rt",
        "src/rc.rt",
        "src/rc/counts.rt",
        "src/rc/object.rt",
        "src/rc/object/counts.rt",
        "src/rc/object/counts/unproved.rt",
        "src/rc/raw.rt",
        "src/rc/weak.rt",
        "src/rt.rt",
        "src/rt/expect.rt",
        "src/shared.rt",
        "src/shared/weak.rt",
        "src/signal.rt",
        "src/slice.rt",
        "src/slice/cached_keys.rt",
        "src/slice/copies.rt",
        "src/slice/sort.rt",
        "src/slot.rt",
        "src/string.rt",
        "src/string/decoding.rt",
        "src/string/drain.rt",
        "src/string/editing.rt",
        "src/string/from_str.rt",
        "src/string/splicing.rt",
        "src/string/unproved.rt",
        "src/sync.rt",
        "src/sync/arc.rt",
        "src/sync/arc/adding.rt",
        "src/sync/arc/counts.rt",
        "src/sync/arc/object.rt",
        "src/sync/arc/object/counts.rt",
        "src/sync/arc/object/counts/unproved.rt",
        "src/sync/arc/object/forms.rt",
        "src/sync/arc/raw.rt",
        "src/sync/arc/weak.rt",
        "src/sync/barrier.rt",
        "src/sync/futex.rt",
        "src/sync/keyed_mutex.rt",
        "src/sync/lazy_lock.rt",
        "src/sync/mutex.rt",
        "src/sync/mutex/at_once.rt",
        "src/sync/mutex/condvar.rt",
        "src/sync/mutex/object.rt",
        "src/sync/once.rt",
        "src/sync/once_lock.rt",
        "src/sync/promise.rt",
        "src/sync/rw_lock.rt",
        "src/sync/rw_lock/guards.rt",
        "src/sync/rw_lock/object.rt",
        "src/sync/tails.rt",
        "src/targets.rt",
        "src/task.rt",
        "src/task/raw.rt",
        "src/third_party.rt",
        "src/third_party/digits.rt",
        "src/third_party/digits/COPYRIGHT",
        "src/third_party/digits/LICENSE-APACHE",
        "src/third_party/digits/LICENSE-MIT",
        "src/third_party/digits/decimal.rt",
        "src/third_party/equivalent.rt",
        "src/third_party/equivalent/LICENSE-APACHE",
        "src/third_party/equivalent/LICENSE-MIT",
        "src/third_party/equivalent/traits.rt",
        "src/third_party/llvm_libc.rt",
        "src/third_party/llvm_libc/LICENSE.TXT",
        "src/third_party/llvm_libc/error_texts.rt",
        "src/third_party/parker.rt",
        "src/third_party/parker/COPYRIGHT",
        "src/third_party/parker/LICENSE-APACHE",
        "src/third_party/parker/LICENSE-MIT",
        "src/third_party/parker/token.rt",
        "src/thread.rt",
        "src/thread/builder.rt",
        "src/thread/current.rt",
        "src/thread/ending.rt",
        "src/thread/local_key.rt",
        "src/thread/orphans.rt",
        "src/thread/parallelism.rt",
        "src/thread/scoped.rt",
        "src/thread/scoped/deferred.rt",
        "src/thread/scoped/handle.rt",
        "src/thread/sleeping.rt",
        "src/time.rt",
        "src/time/clock.rt",
        "src/time/instant.rt",
        "src/time/system.rt",
        "src/vec.rt",
        "src/vec/reusing.rt",
    ),
    "fang_postgres": (
        "src/accounting.rt",
        "src/connection.rt",
        "src/dml.rt",
        "src/lib.rt",
        "src/pool.rt",
        "src/protocol.rt",
        "src/slots.rt",
        "src/transaction.rt",
        "src/wire.rt",
    ),
    "fang": (
        "src/app.rt",
        "src/body_budget.rt",
        "src/body_reader.rt",
        "src/buffered_body.rt",
        "src/buffered_transport_tests.rt",
        "src/chunk_size.rt",
        "src/content_length.rt",
        "src/context.rt",
        "src/context/slots.rt",
        "src/context/tests.rt",
        "src/cors.rt",
        "src/cors/allow_origin.rt",
        "src/cors/field_list.rt",
        "src/cors/lists.rt",
        "src/cors/origins.rt",
        "src/hpack.rt",
        "src/hpack_context.rt",
        "src/hpack_integer.rt",
        "src/hpack_table.rt",
        "src/html.rt",
        "src/html/escaping.rt",
        "src/http2_credit.rt",
        "src/http2_fields.rt",
        "src/http2_fields/bounds.rt",
        "src/http2_frame.rt",
        "src/http2_frame/bounds.rt",
        "src/http2_server.rt",
        "src/http2_server/accounting.rt",
        "src/http2_server/closing.rt",
        "src/http2_server/slot_identity.rt",
        "src/http2_server/transport.rt",
        "src/http2_session.rt",
        "src/http2_session/transitions.rt",
        "src/http2_session/transport_cursor.rt",
        "src/http2_state.rt",
        "src/http2_state/admission.rt",
        "src/input_error.rt",
        "src/input_error/list.rt",
        "src/input_error/report.rt",
        "src/json.rt",
        "src/json_bounds.rt",
        "src/json_record.rt",
        "src/json_record/summary.rt",
        "src/json_scan.rt",
        "src/json_tree.rt",
        "src/lib.rt",
        "src/mime.rt",
        "src/mime/lookup.rt",
        "src/pool.rt",
        "src/pool/completion.rt",
        "src/pool/extra_budget.rt",
        "src/pool/extra_budget/extra_policy.rt",
        "src/pool/extra_tests.rt",
        "src/pool/identity.rt",
        "src/pool/ready.rt",
        "src/pool/ready/binary.rt",
        "src/pool/ready/binary/preflight_tests.rt",
        "src/protocol.rt",
        "src/protocol/binary_headers.rt",
        "src/protocol/chunk_data.rt",
        "src/protocol/framing.rt",
        "src/protocol/head_lines.rt",
        "src/protocol/header_tests.rt",
        "src/protocol/multipart.rt",
        "src/protocol/multipart/stream.rt",
        "src/protocol/multipart/stream_tests.rt",
        "src/protocol/ranges.rt",
        "src/protocol/unsigned.rt",
        "src/protocol/validators.rt",
        "src/protocol/whitespace.rt",
        "src/readiness.rt",
        "src/referrer_policy.rt",
        "src/request_log.rt",
        "src/routing.rt",
        "src/server.rt",
        "src/sse.rt",
        "src/sse/tests.rt",
        "src/stream.rt",
        "src/stream_tests.rt",
        "src/suspend.rt",
        "src/text_input.rt",
        "src/text_input/values.rt",
        "src/trusted_proxies.rt",
        "src/trusted_proxies/policy.rt",
        "src/websocket.rt",
        "src/worker_policy.rt",
    ),
    "fang_uuid": (
        "src/codec.rt",
        "src/lib.rt",
        "src/tests.rt",
        "src/v7.rt",
    ),
    "atuin_record_codec": (
        "src/lib.rt",
        "src/policy.rt",
        "src/status_query.rt",
        "src/status_query_policy.rt",
        "src/status_query_tests.rt",
        "src/tests.rt",
    ),
}

# All five native programs depend on the exact same transitive package
# graph through records. Bazel theorem depsets use postorder, and the
# native default-order body depsets have the pinned stable postorder.
STD_ORDER=("core","os","access","global","alloc","heap","std")
STD_UNPROVED={
    "core":("any-outline-unproved","mem-unproved","object-unproved","slice-disjoint-unproved"),
    "alloc":("alloc-unproved","object-unproved","vec-unproved"),
    "std":("error-unproved","object-unproved","rc-object-counts-unproved","string-unproved","sync-arc-object-counts-unproved"),
}
STD_DIRECT={"core":(),"os":("core",),"access":("core","os"),"global":("core",),
            "alloc":("core","global"),"heap":("core","access","os"),
            "std":("core","access","alloc","global","heap","os")}
PACKAGE_ORDER=("fang_postgres","fang","fang_uuid","atuin_record_codec")
PACKAGE_DIRECT={"fang_postgres":("core","std"),"fang":("core","std"),
                "fang_uuid":("core","std"),"atuin_record_codec":("core","fang","fang_uuid","std")}
OPTIONAL_PROOFS={
    "fang_postgres":("proofs/Invariants.antt","proofs/Lib.antt"),
    "fang":("proofs/ContextSlots.antt","proofs/Cors.antt","proofs/Framing.antt","proofs/HeadLines.antt","proofs/Html.antt","proofs/Http2State.antt","proofs/InputErrors.antt","proofs/Invariants.antt","proofs/JsonStrings.antt","proofs/Lib.antt","proofs/Mime.antt","proofs/TextInput.antt","proofs/TrustedProxies.antt","proofs/Whitespace.antt"),
    "fang_uuid":("proofs/Lib.antt",),"atuin_record_codec":("proofs/Lib.antt",),
}

def native_prefix(directory,repo,crate):
    if crate in STD_ORDER:
        return str(directory/"external"/repo/"library"/crate/crate)
    if crate in PACKAGE_ORDER:
        return str(directory/"external"/(crate+"+")/crate)
    return str(directory/crate)

def native_owner(repo,crate):
    if crate in STD_ORDER:
        return "@@"+repo+"//library/"+crate+":"+crate
    if crate in PACKAGE_ORDER:
        return "@@"+crate+"+//:"+crate
    return "//:"+crate

def native_crates(program):
    own="atuin_postgres_records.tests" if program=="read_test_harness" else "atuin_postgres_records"
    return (*STD_ORDER,*PACKAGE_ORDER,own,program)

def native_theorem_spec(directory,repo,crate):
    suffix=(".theorem" if crate in STD_ORDER or crate in FIXTURE_SOURCES or crate=="read_test_harness"
            else ".linked-theorem" if crate=="atuin_postgres_records.tests" else ".typing")
    return native_prefix(directory,repo,crate)+suffix,native_owner(repo,crate),("RattleTyping" if suffix==".typing" else "RattleTheorem")

def native_source_role(directory,repo,crate):
    if crate in STD_ORDER:
        place="external/"+repo+"/library/"+crate+"/"
        return (crate,False,place+"src/lib.rt",tuple(place+x for x in PINNED_BODY_SOURCES[crate]),STD_DIRECT[crate],True)
    if crate in PACKAGE_ORDER:
        place="external/"+crate+"+/"
        return (crate,False,place+"src/lib.rt",tuple(place+x for x in PINNED_BODY_SOURCES[crate]),PACKAGE_DIRECT[crate],False)
    if crate in ("atuin_postgres_records","atuin_postgres_records.tests"):
        return ("atuin_postgres_records",crate.endswith(".tests"),"src/lib.rt",
                REPOSITORY_SOURCES+TEST_SOURCES,("core","fang_postgres","atuin_record_codec","std"),False)
    if crate=="read_test_harness":
        root="external/"+repo+"/bazel/harness/plain.rt"
        return (crate,False,root,(root,"external/"+repo+"/bazel/harness/protocol.rt"),
                ("core","atuin_postgres_records.tests","std"),False)
    direct=("fang_postgres","atuin_record_codec") if crate in ("read_fixture","write_fixture") else (
        ("fang_postgres",) if crate=="reset_fixture" else ("atuin_record_codec",))
    sources=FIXTURE_SOURCES[crate]
    return (crate,False,sources[0],sources,("core","atuin_postgres_records",*direct,"std"),False)

def interface_specs(directory, repo, crate, step):
    if step not in ("contracts", "theorem"):
        return []
    def standard(name):
        return (str(directory / "external" / repo / "library" / name / (name + ".rti")),
                "@@" + repo + "//library/" + name + ":" + name)
    def package(name):
        return (str(directory / "external" / (name + "+") / (name + ".rti")),
                "@@" + name + "+//:" + name)
    core, std = standard("core"), standard("std")
    pg = package("fang_postgres")
    codec = package("atuin_record_codec")
    if crate == "atuin_postgres_records":
        return [core, pg, codec, std]
    if crate in FIXTURE_SOURCES:
        own = (str(directory / "atuin_postgres_records.rti"), "//:atuin_postgres_records")
        direct = [pg, codec] if crate in ("read_fixture", "write_fixture") else [pg] if crate == "reset_fixture" else [codec]
        return [core, own] + direct + [std]
    if crate == "read_test_harness":
        return [core, (str(directory / "atuin_postgres_records.tests.rti"), "//:atuin_postgres_records.tests"), std]
    raise AssertionError("unexpected source interface crate")


# proofs.bzl contracts_below reads direct nonstandard dependencies and
# the whole standard closure, while shared typing reads all_contracts.
# The pinned Fang PG and UUID libraries use only std, Fang core uses std,
# and the record codec directly uses Fang core, UUID and std.
STANDARD = ("core", "access", "alloc", "global", "heap", "os", "std")
DIRECT_PACKAGES = ("fang_postgres", "atuin_record_codec")
TRANSITIVE_PACKAGES = DIRECT_PACKAGES + ("fang", "fang_uuid")
REPOSITORY_SOURCES = ("src/lib.rt", "src/policy.rt", "src/snapshot.rt", "src/page.rt",
                      "src/rows.rt", "src/write.rt", "src/reset.rt", "src/scoped.rt")
TEST_SOURCES = ("src/tests.rt", "src/write_tests.rt")


def external_contract_specs(directory, repo, crate, step):
    if step not in ("contracts", "theorem", "typing"):
        return {}
    result = {
        str(directory / "external" / repo / "library" / name / (name + ".contracts")):
            "@@" + repo + "//library/" + name + ":" + name
        for name in STANDARD
    }
    names = (TRANSITIVE_PACKAGES if step == "typing" else
             DIRECT_PACKAGES if crate in ("atuin_postgres_records", "read_fixture", "write_fixture") else
             ("fang_postgres",) if crate == "reset_fixture" else
             ("atuin_record_codec",) if crate == "prepared_consumer" else ())
    for name in names:
        result[str(directory / "external" / (name + "+") / (name + ".contracts"))] = "@@" + name + "+//:" + name
    return result


# Exact pinned Rattle checked_logic library map from //bazel:BUILD.bazel,
# with source roots checked by logic.bzl. Only RattleCallTable is an
# alias into a repository generated by Rattle's own use_repo_rule.
LOGIC_ROOTS = (
    ("std", "antt/lib/src"),
    ("native", "antt/lib/native/src"),
    ("collections", "antt/port/collections/src"),
    ("seplogic", "antt/port/seplogic/src"),
    ("RattleIntegers", "logic/semantics/integers/src"),
    ("RattleTrees", "logic/semantics/trees/src"),
    ("RattleIeee", "logic/semantics/ieee/src"),
    ("RattleLanguage", "logic/semantics/language/src"),
    ("RattleTypeCheck", "logic/guarantees/typecheck/src"),
    ("RattleMemory", "logic/semantics/memory/src"),
    ("RattleDenotation", "logic/semantics/denotation/src"),
    ("RattleMachine", "logic/semantics/machine/src"),
    ("RattleGuarantees", "logic/guarantees/src"),
    ("RattleLinuxInputs", "logic/linux/inputs/src"),
    ("RattleAssembly", "logic/assembly/src"),
    ("RattleRoutines", "logic/routines/src"),
    ("RattleCallTable", None),
    ("RattleLinux", "logic/linux/calls/src"),
    ("RattleAssertions", "logic/assertions/src"),
    ("RattleTriples", "logic/triples/src"),
    ("RattleOwnership", "logic/ownership/src"),
    ("RattleSpecs", "logic/specs/src"),
    ("RattleLinuxSignatures", "logic/linux/signatures/src"),
    ("RattleDescriptions", "logic/descriptions/src"),
    ("RattleGenerated", "logic/generated/src"),
    ("RattleSep", "logic/sep/src"),
    ("RattleTypes", "logic/types/src"),
    ("RattleContracts", "logic/contracts/src"),
    ("RattleStatements", "logic/statements/src"),
    ("RattleCoroutines", "logic/coroutines/src"),
    ("RattleTyping", "logic/typing/src"),
    ("RattleFutures", "logic/futures/src"),
    ("RattleGlue", "logic/glue/src"),
    ("reals", "antt/lib/reals/src"),
    ("RattleFloats", "logic/floats/src"),
    ("RattleForeign", "logic/foreign/src"),
    ("RattleSwapping", "logic/swapping/src"),
    ("text", "antt/lib/native-text/src"),
    ("RattleChecker", "logic/checker/src"),
    ("RattleLinuxDescriptors", "logic/linux/descriptors/src"),
    ("RattleReordering", "logic/reordering/src"),
    ("RattleLinuxHost", "logic/linux/host/src"),
)


PINNED_LOGIC_SOURCES = {
    "std": (
        "Algebra.antt",
        "Algebra/Int.antt",
        "Algebra/Ring.antt",
        "Binary.antt",
        "Bool.antt",
        "Bool/Negation.antt",
        "Circle.antt",
        "Circle/LoopSpace.antt",
        "Circle/Winding.antt",
        "Equiv.antt",
        "Fin.antt",
        "Former.antt",
        "HLevel.antt",
        "HLevel/Hierarchy.antt",
        "HProp.antt",
        "HubSpoke.antt",
        "Identity.antt",
        "Int.antt",
        "Lib.antt",
        "List.antt",
        "List/Base.antt",
        "List/Basic.antt",
        "List/Defs.antt",
        "List/Defs/Forall2.antt",
        "List/Defs/IsChain.antt",
        "List/Defs/IsChainCore.antt",
        "List/Defs/IsChainMore.antt",
        "List/Defs/Lex.antt",
        "List/Defs/LexD.antt",
        "List/Defs/MemD.antt",
        "List/Defs/Nodup.antt",
        "List/Defs/Pairwise.antt",
        "List/Defs/Perm.antt",
        "List/Defs/PermD.antt",
        "List/Defs/Sublist.antt",
        "List/Defs/SublistD.antt",
        "List/Defs/Subperm.antt",
        "List/Defs/SubpermCore.antt",
        "List/Defs/SubpermMore.antt",
        "List/Lemmas.antt",
        "List/Membership.antt",
        "List/More.antt",
        "List/Permutation.antt",
        "Logic.antt",
        "Logic/Dec.antt",
        "Logic/Iff.antt",
        "Logic/Or.antt",
        "M.antt",
        "M/Indexed.antt",
        "M/Indexed/Chain.antt",
        "M/Indexed/Final.antt",
        "M/Indexed/Lambek.antt",
        "Mu.antt",
        "Nat.antt",
        "Nat/Compare.antt",
        "Nat/Fin.antt",
        "Nat/Identity.antt",
        "Option.antt",
        "Ordering.antt",
        "Path.antt",
        "Quot.antt",
        "Quot/Defs.antt",
        "Quot/Defs/Quotient.antt",
        "Quot/Defs/Setoid.antt",
        "Quot/FinMap.antt",
        "Quot/Int.antt",
        "Quot/Lemmas.antt",
        "SetTrunc.antt",
        "Sip.antt",
        "Sip/Binary.antt",
        "Sorted.antt",
        "Sum.antt",
        "Torus.antt",
        "Univalence.antt",
        "W.antt",
        "WellFounded.antt",
        "WellFounded/Base.antt",
        "WellFounded/Defs.antt",
        "WellFounded/Defs/Acc.antt",
        "WellFounded/Defs/InvImage.antt",
        "WellFounded/Defs/Nat.antt",
        "WellFounded/Defs/Subrelation.antt",
        "WellFounded/Defs/WellFounded.antt",
        "WellFounded/PSigma.antt",
        "WellFounded/Prod.antt",
    ),
    "native": (
        "Bits.antt",
        "Bool.antt",
        "Bridge.antt",
        "Compare.antt",
        "Decide.antt",
        "DivMod.antt",
        "Examples.antt",
        "Fin.antt",
        "Gcd.antt",
        "Int.antt",
        "Int/Bridge.antt",
        "Int/Defs.antt",
        "Int/Div.antt",
        "Int/Examples.antt",
        "Int/Order.antt",
        "Int/Parts.antt",
        "Int/Ring.antt",
        "Int/Universal.antt",
        "Laws.antt",
        "Lib.antt",
        "List.antt",
        "Nat.antt",
        "Numerals.antt",
        "OmegaExamples.antt",
        "Rat.antt",
        "Rat/Dec.antt",
        "Rat/Defs.antt",
        "Rat/Examples.antt",
        "Rat/FieldLaws.antt",
        "Rat/Floor.antt",
        "Rat/Frac.antt",
        "Rat/LowestTerms.antt",
        "Rat/Num.antt",
        "Rat/Order.antt",
        "Rat/Universal.antt",
        "Str.antt",
    ),
    "collections": (
        "AddMonoid.antt",
        "Bool.antt",
        "BooleanAlgebra.antt",
        "BoundedOrder.antt",
        "Category.antt",
        "Disjoint.antt",
        "Embedding.antt",
        "Equiv.antt",
        "Finset.antt",
        "Finsupp.antt",
        "Finsupp/Nat.antt",
        "Fintype.antt",
        "Function.antt",
        "Lattice.antt",
        "Lib.antt",
        "List.antt",
        "Logic.antt",
        "Multiset.antt",
        "Nat.antt",
        "Nat/Find.antt",
        "Part.antt",
        "PartialOrder.antt",
        "Quot.antt",
        "Set.antt",
    ),
    "seplogic": (
        "Bi.antt",
        "Bi/Alloc.antt",
        "Bi/Assign.antt",
        "Bi/Assign/Defs.antt",
        "Bi/Assign/Defs/Assigns.antt",
        "Bi/BUpd.antt",
        "Bi/BUpd/AtPcs.antt",
        "Bi/BUpd/AtUra.antt",
        "Bi/Basic.antt",
        "Bi/Basic/AtOp.antt",
        "Bi/Basic/AtPcs.antt",
        "Bi/Basic/Defs.antt",
        "Bi/Basic/Defs/Entailment.antt",
        "Bi/Basic/Defs/Entails.antt",
        "Bi/BigOp.antt",
        "Bi/Class.antt",
        "Bi/Class/Base.antt",
        "Bi/Class/Bi.antt",
        "Bi/Class/Laws.antt",
        "Bi/Class/OverBase.antt",
        "Bi/ClassNotation.antt",
        "Bi/Classes.antt",
        "Bi/Connectives.antt",
        "Bi/Connectives/AtOp.antt",
        "Bi/Connectives/AtPcs.antt",
        "Bi/Connectives/AtUra.antt",
        "Bi/Derived.antt",
        "Bi/Derived/Defs.antt",
        "Bi/Derived/Defs/BiBase.antt",
        "Bi/DerivedLaws.antt",
        "Bi/DerivedLaws/Defs.antt",
        "Bi/DerivedLaws/Defs/BiEntails.antt",
        "Bi/DerivedLaws/Entails.antt",
        "Bi/DerivedLaws2.antt",
        "Bi/DerivedLaws3.antt",
        "Bi/FUpd.antt",
        "Bi/Instance.antt",
        "Bi/Instance/Defs.antt",
        "Bi/Instance/Defs/SepProp.antt",
        "Bi/Instance/Defs/SepPropCore.antt",
        "Bi/Instance/Defs/SepPropMore.antt",
        "Bi/Instance/Lemmas.antt",
        "Bi/Lift.antt",
        "Bi/Lift/Base.antt",
        "Bi/Lift/Defs.antt",
        "Bi/Lift/Defs/IsFactor.antt",
        "Bi/Lift/Defs/Retract.antt",
        "Bi/Lift/Defs/SepProp.antt",
        "Bi/Lift/Defs/StorableL.antt",
        "Bi/Lift/Lemmas.antt",
        "Bi/Lift/Storable.antt",
        "Bi/Model.antt",
        "Bi/Notation.antt",
        "Bi/OwnFold.antt",
        "Bi/Persistently.antt",
        "Bi/Persistently/AtRa.antt",
        "Bi/Persistently/AtUra.antt",
        "Bi/Region.antt",
        "Bi/SProp.antt",
        "Bi/SProp/SepProp.antt",
        "Bi/Sat.antt",
        "Bi/Smoke.antt",
        "Bi/Wsat.antt",
        "Consistency.antt",
        "Consistency/Smoke.antt",
        "Lib.antt",
        "ProofMode.antt",
        "ProofMode/BigOp.antt",
        "ProofMode/Classes.antt",
        "ProofMode/ClassesMake.antt",
        "ProofMode/Expr.antt",
        "ProofMode/Instances.antt",
        "ProofMode/InstancesFrame.antt",
        "ProofMode/InstancesMake.antt",
        "ProofMode/InstancesOwn.antt",
        "ProofMode/InstancesOwn/IsOp.antt",
        "ProofMode/InstancesUpdates.antt",
        "ProofMode/Invariants.antt",
        "ProofMode/Modalities.antt",
        "ProofMode/Modalities/Defs.antt",
        "ProofMode/Modalities/Defs/ModalityAction.antt",
        "ProofMode/ModalityInstances.antt",
        "ProofMode/Region.antt",
        "ProofMode/Smoke.antt",
        "ProofMode/Tactics.antt",
        "ProofMode/Tactics/Apply.antt",
        "ProofMode/Tactics/Assumption.antt",
        "ProofMode/Tactics/Cases.antt",
        "ProofMode/Tactics/Clear.antt",
        "ProofMode/Tactics/Combine.antt",
        "ProofMode/Tactics/ExFalso.antt",
        "ProofMode/Tactics/Exists.antt",
        "ProofMode/Tactics/Frame.antt",
        "ProofMode/Tactics/Have.antt",
        "ProofMode/Tactics/HaveCore.antt",
        "ProofMode/Tactics/Induction.antt",
        "ProofMode/Tactics/Intro.antt",
        "ProofMode/Tactics/LeftRight.antt",
        "ProofMode/Tactics/Mod.antt",
        "ProofMode/Tactics/ModIntro.antt",
        "ProofMode/Tactics/Pure.antt",
        "ProofMode/Tactics/Revert.antt",
        "ProofMode/Tactics/Specialize.antt",
        "ProofMode/Tactics/Split.antt",
        "Ra.antt",
        "Ra/Auth.antt",
        "Ra/Auth/Defs.antt",
        "Ra/Auth/Defs/excl_at.antt",
        "Ra/Basic.antt",
        "Ra/Category.antt",
        "Ra/Category/Defs.antt",
        "Ra/Category/Defs/RaHom.antt",
        "Ra/Category/Defs/UraHom.antt",
        "Ra/Category/PEmpty.antt",
        "Ra/Category/PUnit.antt",
        "Ra/Category/RaCat.antt",
        "Ra/Category/UraCat.antt",
        "Ra/Cocone.antt",
        "Ra/Cocone/Base.antt",
        "Ra/Cocone/Defs.antt",
        "Ra/Cocone/Defs/CompatibleCocone.antt",
        "Ra/Cocone/Defs/ISum.antt",
        "Ra/Cocone/Defs/ISumCore.antt",
        "Ra/Cocone/Defs/ISumMore.antt",
        "Ra/Constructions.antt",
        "Ra/Constructions/Defs.antt",
        "Ra/Constructions/Defs/Emb.antt",
        "Ra/Constructions/Defs/UEmb.antt",
        "Ra/Constructions/Opt.antt",
        "Ra/Constructions/Prod.antt",
        "Ra/Constructions/Sum.antt",
        "Ra/Equiv.antt",
        "Ra/Equiv/UEmb.antt",
        "Ra/IProd.antt",
        "Ra/IndexedSum.antt",
        "Ra/IndexedSum/Base.antt",
        "Ra/IndexedSum/Defs.antt",
        "Ra/IndexedSum/Defs/ISum.antt",
        "Ra/IndexedSum/Defs/ISumCore.antt",
        "Ra/IndexedSum/Defs/ISumMore.antt",
        "Ra/IndexedSum/ISumOpt.antt",
        "Ra/IndexedSum/Lemmas.antt",
        "Ra/Instances.antt",
        "Ra/Instances/AsViewRa.antt",
        "Ra/Instances/Defs.antt",
        "Ra/Instances/Defs/Ag.antt",
        "Ra/Instances/Excl.antt",
        "Ra/Instances/FinsuppNat.antt",
        "Ra/Instances/NatAdd.antt",
        "Ra/Instances/OneShot.antt",
        "Ra/Pcs.antt",
        "Ra/Pcs/Idem.antt",
        "Ra/Region.antt",
        "Ra/Region/Defs.antt",
        "Ra/Region/Defs/Carrier.antt",
        "Ra/Region/Defs/KeyMap.antt",
        "Ra/Region/Defs/Wb.antt",
        "Ra/Share.antt",
        "Ra/Share/Defs.antt",
        "Ra/Share/Defs/PosShare.antt",
        "Ra/Smoke.antt",
        "Ra/TreeShare.antt",
        "Ra/TreeShare/Base.antt",
        "Ra/TreeShare/Defs.antt",
        "Ra/TreeShare/Defs/BinTree.antt",
        "Ra/TreeShare/Defs/PosShare.antt",
        "Ra/TreeShare/Lemmas.antt",
        "Ra/Ura.antt",
        "Sem.antt",
        "Sem/AdequateSem.antt",
        "Sem/CallStack.antt",
        "Sem/CallStack/Defs.antt",
        "Sem/CallStack/Defs/Cfg.antt",
        "Sem/CallStack/Defs/Stack.antt",
        "Sem/FUpd.antt",
        "Sem/Labels.antt",
        "Sem/Prog.antt",
        "Sem/Prog/Hoare.antt",
        "Sem/ProofMode.antt",
        "Sem/SmokeFUpd.antt",
        "Sem/Wpt.antt",
        "Sem/Wpt/Defs.antt",
        "Sem/Wpt/Defs/OrdCont.antt",
        "Sem/Wpt/Frameable.antt",
        "Smoke.antt",
        "Util.antt",
        "Util/Acc.antt",
        "Util/Acc/Option.antt",
        "Util/List.antt",
        "Util/Minimal.antt",
        "Util/Namespace.antt",
        "Util/Progress.antt",
        "Util/SetAlgebra.antt",
        "Util/Smoke.antt",
    ),
    "RattleIntegers": (
        "Integer.antt",
        "Lib.antt",
        "Proofs.antt",
        "Proofs/Integer.antt",
        "Proofs/Modulo.antt",
    ),
    "RattleTrees": (
        "Lib.antt",
        "Node.antt",
        "Proofs.antt",
        "Proofs/Tree.antt",
        "Tree.antt",
        "Tree/Encoding.antt",
    ),
    "RattleIeee": (
        "Arithmetic.antt",
        "Bits.antt",
        "Compare.antt",
        "Convert.antt",
        "Float.antt",
        "Lib.antt",
        "Round.antt",
    ),
    "RattleLanguage": (
        "Bits.antt",
        "Bytes.antt",
        "Floats.antt",
        "Layout.antt",
        "Layout/Rules.antt",
        "Layout/Scalars.antt",
        "Layout/Shapes.antt",
        "Lib.antt",
        "Limits.antt",
        "MemoryOp.antt",
        "Operators.antt",
        "Options.antt",
        "Proofs.antt",
        "Proofs/Bytes.antt",
        "Proofs/Copying.antt",
        "Proofs/Copying/Bytes.antt",
        "Proofs/Copying/Scalars.antt",
        "Proofs/Copying/Shapes.antt",
        "Proofs/Copying/Stores.antt",
        "Proofs/EveryLayout.antt",
        "Proofs/Floats.antt",
        "Proofs/Information.antt",
        "Proofs/Layout.antt",
        "Proofs/Options.antt",
        "Proofs/Sizes.antt",
        "Proofs/Usable.antt",
        "Proofs/Usable/Arrangements.antt",
        "Proofs/Usable/Cases.antt",
        "Proofs/Usable/Checks.antt",
        "Proofs/Usable/Conditions.antt",
        "Proofs/Usable/Fields.antt",
        "Proofs/Usable/Inputs.antt",
        "Proofs/Usable/Layouts.antt",
        "Proofs/Usable/Lists.antt",
        "Proofs/Usable/NoTag.antt",
        "Proofs/Usable/Numbers.antt",
        "Proofs/Usable/Plans.antt",
        "Proofs/Usable/Sound.antt",
        "Proofs/Usable/TagInFront.antt",
        "Proofs/Usable/TagInNiche.antt",
        "Proofs/Value.antt",
        "Syntax.antt",
        "Target.antt",
        "Types.antt",
        "Value.antt",
    ),
    "RattleTypeCheck": (
        "Bodies.antt",
        "Headers.antt",
        "Items.antt",
        "Kinds.antt",
        "Lib.antt",
        "OpenTerms.antt",
        "Reports.antt",
        "Rvalues.antt",
        "Scalars.antt",
        "Vectors.antt",
    ),
    "RattleMemory": (
        "Lib.antt",
        "Memory.antt",
        "Proofs.antt",
        "Proofs/Memory.antt",
        "Result.antt",
        "ThreadLocals.antt",
    ),
    "RattleDenotation": (
        "Bulk.antt",
        "Constants.antt",
        "Context.antt",
        "Coroutine.antt",
        "Denotation.antt",
        "Expressions.antt",
        "Intrinsics.antt",
        "Lib.antt",
        "Operations.antt",
        "Platform.antt",
        "Program.antt",
        "Sha256.antt",
        "Tables.antt",
        "Vectors.antt",
    ),
    "RattleMachine": (
        "Fairness.antt",
        "History.antt",
        "Lib.antt",
        "Machine.antt",
        "Proofs.antt",
        "Proofs/Fairness.antt",
        "Proofs/History.antt",
        "Proofs/Messages.antt",
        "Proofs/Progress.antt",
        "Statics.antt",
        "Thread.antt",
        "World.antt",
    ),
    "RattleGuarantees": (
        "Calls.antt",
        "Crates.antt",
        "Guarantee.antt",
        "Index.antt",
        "Lib.antt",
        "Limit.antt",
        "Proofs.antt",
        "Proofs/Endings.antt",
        "Proofs/Termination.antt",
        "Proofs/Threads.antt",
        "Typed.antt",
        "Verified.antt",
    ),
    "RattleLinuxInputs": (
        "Inputs.antt",
        "Lib.antt",
    ),
    "RattleAssembly": (
        "Body.antt",
        "Bytes.antt",
        "Calls.antt",
        "Encoding.antt",
        "Floats.antt",
        "Forms.antt",
        "Lib.antt",
        "Machine.antt",
        "Mnemonics.antt",
        "Mnemonics/Avx512.antt",
        "Mnemonics/Floats.antt",
        "Mnemonics/General.antt",
        "Mnemonics/Places.antt",
        "Mnemonics/Registers.antt",
        "Mnemonics/Vectors.antt",
        "Notation.antt",
        "Operands.antt",
        "Operations.antt",
        "Proofs.antt",
        "Proofs/Areas.antt",
        "Proofs/Bits.antt",
        "Proofs/Fields.antt",
        "Proofs/Filling.antt",
        "Proofs/Floats.antt",
        "Proofs/Lanes.antt",
        "Proofs/Masks.antt",
        "Proofs/Running.antt",
        "Scalar.antt",
        "State.antt",
        "Vector.antt",
        "Wide.antt",
        "WideNotation.antt",
    ),
    "RattleRoutines": (
        "Lib.antt",
        "Pointers.antt",
        "Tree.antt",
        "Verified.antt",
    ),
    "RattleCallTable": (
        "Abi/Commands.antt",
        "Abi/ElfNumbers.antt",
        "Abi/Errno.antt",
        "Abi/Flags.antt",
        "Abi/Lib.antt",
        "Abi/Sysno.antt",
        "Abi/Wait.antt",
        "Base/Bits.antt",
        "Base/Lib.antt",
        "Base/Prelude.antt",
        "Init.antt",
        "Init/Basic.antt",
        "Lib.antt",
        "Linux/External/Checks.antt",
        "Linux/External/Lib.antt",
        "Linux/External/Rows.antt",
        "Linux/External/Signature.antt",
        "Linux/Lib.antt",
        "Machine/Interface.antt",
        "Machine/Lib.antt",
        "Std/BitVec.antt",
        "Std/Fin.antt",
        "Std/Int.antt",
        "Std/Lib.antt",
        "Std/List.antt",
        "Std/Nat.antt",
        "Std/Option.antt",
    ),
    "RattleLinux": (
        "Attributes.antt",
        "Calls.antt",
        "Lib.antt",
        "Messages.antt",
        "Proofs.antt",
        "Row.antt",
        "Rows.antt",
        "SystemCalls.antt",
        "Translation.antt",
        "Vectored.antt",
    ),
    "RattleAssertions": (
        "Algebra.antt",
        "Assertion.antt",
        "Derived.antt",
        "Ghost.antt",
        "Lib.antt",
        "Quantifiers.antt",
        "Shares.antt",
        "Views.antt",
    ),
    "RattleTriples": (
        "Fold.antt",
        "Leading.antt",
        "Lib.antt",
        "Locations.antt",
        "Measure.antt",
        "Memory.antt",
        "Milestones.antt",
        "Obligations.antt",
        "Outside.antt",
        "Permissions.antt",
        "Rule.antt",
        "State.antt",
        "State/Blocks.antt",
        "State/Book.antt",
        "State/Bytes.antt",
        "State/Counting.antt",
        "State/Ledger.antt",
        "State/Messages.antt",
        "State/Reasons.antt",
        "State/Roll.antt",
        "State/Sleep.antt",
        "State/Trace.antt",
        "Tests.antt",
        "Triple.antt",
    ),
    "RattleOwnership": (
        "Alive.antt",
        "Atom.antt",
        "Builtin.antt",
        "Builtin/Simd.antt",
        "Ends.antt",
        "Formula.antt",
        "Formula/Algebras.antt",
        "Formula/Binders.antt",
        "Formula/Carrying.antt",
        "Formula/Forms.antt",
        "Lib.antt",
        "Lifetime.antt",
        "Marking.antt",
        "Meaning.antt",
        "Model.antt",
        "Name.antt",
        "Needs.antt",
        "Observations.antt",
        "Observations/Observing.antt",
        "Observations/Tracking.antt",
        "Place.antt",
        "Place/Alignments.antt",
        "Place/Niches.antt",
        "Place/OwnTags.antt",
        "Place/Pin.antt",
        "Proofs.antt",
        "Proofs/Lifetime.antt",
        "Proofs/Marks.antt",
        "References.antt",
        "Setting.antt",
        "Shift.antt",
        "Slice.antt",
        "Slice/Masks.antt",
        "Source.antt",
        "Stage.antt",
        "Stored.antt",
        "Stored/Marks.antt",
        "Stored/Meaning.antt",
        "Stored/SameName.antt",
        "Stored/Setting.antt",
        "Stored/World.antt",
        "Tokens.antt",
        "Values.antt",
        "Word.antt",
    ),
    "RattleSpecs": (
        "Accounts.antt",
        "Ambient.antt",
        "Bounds.antt",
        "Contract.antt",
        "Crate.antt",
        "Exports.antt",
        "Exports/OneTriple.antt",
        "Forms.antt",
        "Forms/Constants.antt",
        "Forms/Debts.antt",
        "Forms/Facts.antt",
        "Forms/Header.antt",
        "Forms/Needs.antt",
        "Forms/Picking.antt",
        "Lib.antt",
        "Loading.antt",
        "Markers.antt",
        "Marking.antt",
        "Objects.antt",
        "Owing.antt",
        "Proofs.antt",
        "Proofs/Bounds.antt",
        "Proofs/Observed.antt",
        "Proofs/ObservedAtLevels.antt",
        "Proofs/SepAssertion.antt",
        "Proofs/SepDerived.antt",
        "Proofs/SepFold.antt",
        "Proofs/SepGhost.antt",
        "Proofs/SepLeads.antt",
        "Proofs/SepMilestones.antt",
        "Proofs/SepObtaining.antt",
        "Proofs/SepOperationsLedger.antt",
        "Proofs/SepQuantifiers.antt",
        "Proofs/SepRule.antt",
        "Proofs/SepScript.antt",
        "Proofs/SepStateRoll.antt",
        "Proofs/SepTriple.antt",
        "Proofs/SepTripleStarting.antt",
        "Proofs/SepWeaken.antt",
        "Proofs/Spec.antt",
        "Proofs/TypesAlive.antt",
        "Proofs/TypesStoredWorld.antt",
        "Proofs/Updates.antt",
        "Runtime.antt",
        "Spec.antt",
        "Steps.antt",
        "SystemCalls.antt",
        "Tables.antt",
        "Termination.antt",
        "ThisTarget.antt",
        "Thread.antt",
        "Threads.antt",
        "Weakening.antt",
        "Witness.antt",
    ),
    "RattleLinuxSignatures": (
        "Commands.antt",
        "Lib.antt",
        "Shapes.antt",
        "Signatures.antt",
    ),
    "RattleDescriptions": (
        "Callable.antt",
        "Calls.antt",
        "Changing.antt",
        "Clauses.antt",
        "Crate.antt",
        "DataType.antt",
        "Derived.antt",
        "Function.antt",
        "Futures.antt",
        "Generics.antt",
        "Generics/Any.antt",
        "Generics/ByLifetimes.antt",
        "Generics/Ending.antt",
        "Generics/Family.antt",
        "Generics/GenericMethod.antt",
        "Generics/Groups.antt",
        "Generics/Hiding.antt",
        "Generics/Picked.antt",
        "Generics/Promise.antt",
        "Heads.antt",
        "Io.antt",
        "Io/Codec.antt",
        "Io/Inputs.antt",
        "Io/Known.antt",
        "Io/Launched.antt",
        "Io/Models.antt",
        "Io/Owning.antt",
        "Io/Sessions.antt",
        "Io/Started.antt",
        "Io/Tokens.antt",
        "Lib.antt",
        "Linking.antt",
        "Linking/Builtins.antt",
        "Linking/Constant.antt",
        "Linking/Crates.antt",
        "Linking/Finding.antt",
        "Linking/Goals.antt",
        "Linking/HostFacts.antt",
        "Linking/Main.antt",
        "Linking/Marking.antt",
        "Linking/Parts.antt",
        "Linking/ReadOnly.antt",
        "Linking/Refinement.antt",
        "Linking/Sorting.antt",
        "Linking/Starts.antt",
        "Locking.antt",
        "Mode.antt",
        "Pointers.antt",
        "Program.antt",
        "Proofs.antt",
        "Proofs/IoModels.antt",
        "Prototype.antt",
        "Reader.antt",
        "Rings.antt",
        "Rows.antt",
        "Spec.antt",
        "ThreadLocal.antt",
        "Tuple.antt",
        "Use.antt",
        "Variance.antt",
    ),
    "RattleGenerated": (
        "Copying.antt",
        "Granted.antt",
        "Guards.antt",
        "Instances.antt",
        "Lib.antt",
        "Linking.antt",
        "Logic.antt",
        "Logic/Claims.antt",
        "Logic/Conditions.antt",
        "Logic/Constants.antt",
        "Logic/Contents.antt",
        "Logic/Drops.antt",
        "Logic/Families.antt",
        "Logic/Lifetimes.antt",
        "Logic/Marked.antt",
        "Logic/Members.antt",
        "Logic/OneTriple.antt",
        "Logic/Opaque.antt",
        "Logic/Shown.antt",
        "Logic/Special.antt",
        "Logic/Specs.antt",
        "Logic/Stages.antt",
        "Logic/Types.antt",
        "Logic/Types/Code.antt",
        "Logic/Types/Forms.antt",
        "Logic/Types/Ghosts.antt",
        "Logic/Types/Invariants.antt",
        "Logic/Types/Kept.antt",
        "Logic/Types/Markers.antt",
        "Logic/Types/Pointers.antt",
        "Logic/Types/Rules.antt",
        "Logic/Types/Signatures.antt",
        "Logic/Types/Values.antt",
        "Marking.antt",
        "Never.antt",
        "PointerMethods.antt",
        "Prelude.antt",
        "Prelude/Acquiring.antt",
        "Prelude/Allowed.antt",
        "Prelude/CallNames.antt",
        "Prelude/Locks.antt",
        "Prelude/Raising.antt",
        "Prelude/Runs.antt",
        "Prelude/TotalIf.antt",
        "Prelude/Triples.antt",
        "Proofs.antt",
        "Proofs/FirstValues.antt",
        "Ranges.antt",
        "Rules.antt",
        "Source.antt",
        "Source/Claims.antt",
        "Source/Code.antt",
        "Source/Data.antt",
        "Source/Families.antt",
        "Source/Functions.antt",
        "Source/Futures.antt",
        "Source/GenericMethods.antt",
        "Source/Generics.antt",
        "Source/Lifetimes.antt",
        "Source/Main.antt",
        "Source/MethodRules.antt",
        "Source/Pointers.antt",
        "Source/Traits.antt",
        "Source/Types.antt",
        "StatedFacts.antt",
        "Statics.antt",
        "Statics/Cells.antt",
        "Statics/Constants.antt",
        "Statics/FirstValues.antt",
        "Statics/Integers.antt",
        "Statics/Laws.antt",
        "Statics/Shape.antt",
        "Tables.antt",
        "Terms.antt",
    ),
    "RattleSep": (
        "Adequate.antt",
        "Adequate/Books.antt",
        "Adequate/Calls.antt",
        "Adequate/Count.antt",
        "Adequate/Endless.antt",
        "Adequate/Excuses.antt",
        "Adequate/Fair.antt",
        "Adequate/Findings.antt",
        "Adequate/Limits.antt",
        "Adequate/Machine.antt",
        "Adequate/Mirror.antt",
        "Adequate/Plans.antt",
        "Adequate/Pool.antt",
        "Adequate/Runs.antt",
        "Adequate/Seats.antt",
        "Adequate/Settled.antt",
        "Adequate/Sleepers.antt",
        "Adequate/Thread.antt",
        "Adequate/Traps.antt",
        "Adequate/Watching.antt",
        "Assertion.antt",
        "Conclusion.antt",
        "Cost.antt",
        "Derived.antt",
        "Fold.antt",
        "Ghost.antt",
        "Lib.antt",
        "Measure.antt",
        "Memory.antt",
        "Milestones.antt",
        "Obtaining.antt",
        "Operations.antt",
        "Operations/Algebra.antt",
        "Operations/Allocation.antt",
        "Operations/Atomics.antt",
        "Operations/Attributes.antt",
        "Operations/Blocking.antt",
        "Operations/BufferLists.antt",
        "Operations/Fields.antt",
        "Operations/Ledger.antt",
        "Operations/Ledger/Handing.antt",
        "Operations/Ledger/Joining.antt",
        "Operations/Ledger/Settling.antt",
        "Operations/Messages.antt",
        "Operations/Plain.antt",
        "Operations/Provenance.antt",
        "Operations/Reasons.antt",
        "Operations/Reports.antt",
        "Operations/Requests.antt",
        "Operations/SeqCst.antt",
        "Operations/SystemCalls.antt",
        "Operations/ThreadLocals.antt",
        "Outside.antt",
        "Place.antt",
        "Places.antt",
        "Places/Aggregates.antt",
        "Places/Agreement.antt",
        "Places/Alignments.antt",
        "Places/Arrays.antt",
        "Places/BareTags.antt",
        "Places/Fields.antt",
        "Places/Floats.antt",
        "Places/Laws.antt",
        "Places/Layouts.antt",
        "Places/Niches.antt",
        "Places/Offsets.antt",
        "Places/OwnTags.antt",
        "Places/Padding.antt",
        "Places/Plans.antt",
        "Places/Restricted.antt",
        "Places/Runs.antt",
        "Places/Shapes.antt",
        "Places/Structs.antt",
        "Places/Typing.antt",
        "Places/Variants.antt",
        "Places/Vectors.antt",
        "Proofs.antt",
        "Proofs/Adequacy.antt",
        "Proofs/Claim.antt",
        "Proofs/Closing.antt",
        "Proofs/Elements.antt",
        "Proofs/FairRuns.antt",
        "Proofs/Floats.antt",
        "Proofs/Fold.antt",
        "Proofs/Ieee.antt",
        "Proofs/Ieee/Bits.antt",
        "Proofs/Ieee/Chain.antt",
        "Proofs/Ieee/Class.antt",
        "Proofs/Ieee/Compare.antt",
        "Proofs/Ieee/Digits.antt",
        "Proofs/Ieee/Exact.antt",
        "Proofs/Ieee/Fields.antt",
        "Proofs/Ieee/Fits.antt",
        "Proofs/Ieee/Kept.antt",
        "Proofs/Ieee/Monotone.antt",
        "Proofs/Ieee/Nan.antt",
        "Proofs/Ieee/Nearest.antt",
        "Proofs/Ieee/Numbers.antt",
        "Proofs/Ieee/Order.antt",
        "Proofs/Ieee/Results.antt",
        "Proofs/Ieee/Signs.antt",
        "Proofs/Leads.antt",
        "Proofs/MainThread.antt",
        "Proofs/Model.antt",
        "Proofs/OneStep.antt",
        "Proofs/Operators.antt",
        "Proofs/OrdinaryRuns.antt",
        "Proofs/OrdinarySteps.antt",
        "Proofs/Possible.antt",
        "Proofs/Predicates.antt",
        "Proofs/Requests.antt",
        "Proofs/Rule.antt",
        "Proofs/Runs.antt",
        "Proofs/Sleepers.antt",
        "Proofs/Solution.antt",
        "Proofs/Totality.antt",
        "Proofs/Units.antt",
        "Proofs/Waking.antt",
        "Proofs/Wanted.antt",
        "Proofs/Weaken.antt",
        "Quantifiers.antt",
        "Rule.antt",
        "Script.antt",
        "Signature.antt",
        "State.antt",
        "State/Accessing.antt",
        "State/Addresses.antt",
        "State/Ages.antt",
        "State/Allocating.antt",
        "State/Blocks.antt",
        "State/Blocks/Exposing.antt",
        "State/Book.antt",
        "State/Buffers.antt",
        "State/Bytes.antt",
        "State/Calls.antt",
        "State/Cells.antt",
        "State/Ending.antt",
        "State/Finding.antt",
        "State/Fresh.antt",
        "State/Halves.antt",
        "State/Heap.antt",
        "State/Initial.antt",
        "State/Interpretation.antt",
        "State/Locals.antt",
        "State/Log.antt",
        "State/Messages.antt",
        "State/Model.antt",
        "State/Roll.antt",
        "State/Setbacks.antt",
        "State/Sleep.antt",
        "State/Spans.antt",
        "State/Steps.antt",
        "State/Threads.antt",
        "State/Trace.antt",
        "State/Values.antt",
        "State/Wait.antt",
        "State/Word.antt",
        "Statements.antt",
        "Statements/Accesses.antt",
        "Statements/Aligned.antt",
        "Statements/Constants.antt",
        "Statements/Control.antt",
        "Statements/Conversions.antt",
        "Statements/Copies.antt",
        "Statements/Effects.antt",
        "Statements/Expressions.antt",
        "Statements/Features.antt",
        "Statements/Floats.antt",
        "Statements/Known.antt",
        "Statements/LaneAccesses.antt",
        "Statements/Lanes.antt",
        "Statements/Loops.antt",
        "Statements/Offsets.antt",
        "Statements/Operands.antt",
        "Statements/Pointers.antt",
        "Statements/Restricted.antt",
        "Statements/Rules.antt",
        "Statements/Scalars.antt",
        "Statements/Scopes.antt",
        "Statements/Steps.antt",
        "Statements/Switches.antt",
        "Statements/Symbolic.antt",
        "Statements/Unaligned.antt",
        "Statements/Vectors.antt",
        "Statements/Waiting.antt",
        "Statements/Wide.antt",
        "Triple.antt",
        "Triple/Closed.antt",
        "Triple/Predicates.antt",
        "Typing.antt",
    ),
    "RattleTypes": (
        "Alive.antt",
        "Binders.antt",
        "Builtin.antt",
        "Builtin/Chars.antt",
        "Builtin/Elastic.antt",
        "Builtin/Floats.antt",
        "Builtin/Frozen.antt",
        "Builtin/Mutable.antt",
        "Builtin/Nested.antt",
        "Builtin/Niches.antt",
        "Builtin/Owned.antt",
        "Builtin/Pinned.antt",
        "Builtin/PointerSize.antt",
        "Builtin/Pointers.antt",
        "Builtin/Restricted.antt",
        "Builtin/Shared.antt",
        "Builtin/SharedPinMut.antt",
        "Builtin/SharedPins.antt",
        "Builtin/Simd.antt",
        "Carrying.antt",
        "Carrying/Unchanged.antt",
        "FloatSource.antt",
        "Forms.antt",
        "Formula.antt",
        "Lib.antt",
        "Lifetime.antt",
        "Marking.antt",
        "Marks.antt",
        "Model.antt",
        "Name.antt",
        "Observations.antt",
        "Observing.antt",
        "Pin.antt",
        "Rules.antt",
        "Rules/Algebras.antt",
        "Rules/Borrows.antt",
        "Rules/Held.antt",
        "Rules/Inclusion.antt",
        "Rules/Invariants.antt",
        "Rules/Large.antt",
        "Rules/Loans.antt",
        "Rules/Ownership.antt",
        "Rules/Returns.antt",
        "Rules/Threadless.antt",
        "Rules/Words.antt",
        "SameName.antt",
        "Setting.antt",
        "Slice.antt",
        "Slice/Arrays.antt",
        "Slice/Buffers.antt",
        "Slice/Elements.antt",
        "Slice/Lengths.antt",
        "Slice/Masks.antt",
        "Slice/References.antt",
        "Stage.antt",
        "Stored.antt",
        "Stored/Borrows.antt",
        "Stored/Inclusion.antt",
        "Stored/Invariants.antt",
        "Stored/Loans.antt",
        "Stored/Returns.antt",
        "Stored/Setting.antt",
        "Stored/World.antt",
        "Tracking.antt",
        "Word.antt",
        "World.antt",
    ),
    "RattleContracts": (
        "Ambient.antt",
        "AtomicSteps.antt",
        "Bounds.antt",
        "Contract.antt",
        "Copy.antt",
        "Crate.antt",
        "Forms.antt",
        "Forms/Constants.antt",
        "Forms/Debts.antt",
        "Forms/Facts.antt",
        "Forms/Header.antt",
        "Forms/ImplTrait.antt",
        "Forms/Instead.antt",
        "Forms/IoClauses.antt",
        "Forms/PayingDrop.antt",
        "Forms/RunsMain.antt",
        "Lib.antt",
        "Limits.antt",
        "Link.antt",
        "Main.antt",
        "Markers.antt",
        "Objects.antt",
        "Opaque.antt",
        "Owing.antt",
        "Program.antt",
        "Proofs.antt",
        "Proofs/Declared.antt",
        "Proofs/Digits.antt",
        "Proofs/Dyn.antt",
        "Proofs/Exports.antt",
        "Proofs/Fields.antt",
        "Proofs/Loading.antt",
        "Proofs/Markers.antt",
        "Proofs/Marking.antt",
        "Proofs/Parts.antt",
        "Proofs/Program.antt",
        "Proofs/Restricted.antt",
        "Proofs/Slices.antt",
        "Proofs/Spec.antt",
        "Proofs/Start.antt",
        "Proofs/Updates.antt",
        "Proofs/WordOps.antt",
        "Returning.antt",
        "Safe.antt",
        "Safe/Borrows.antt",
        "Safe/Control.antt",
        "Safe/Debts.antt",
        "Safe/Indirect.antt",
        "Safe/Places.antt",
        "Safe/TypingContext.antt",
        "Spec.antt",
        "Steps.antt",
        "Theorem.antt",
        "Thread.antt",
        "Threads.antt",
        "Threads/Cells.antt",
        "Threads/Escrows.antt",
        "Threads/Finish.antt",
        "Threads/Joining.antt",
        "Threads/Keys.antt",
        "Threads/Locals.antt",
        "Threads/Spawning.antt",
        "Threads/Start.antt",
        "Threads/Statics.antt",
        "Threads/Winding.antt",
        "Weakening.antt",
        "Witness.antt",
    ),
    "RattleStatements": (
        "Any.antt",
        "Changing.antt",
        "Clauses.antt",
        "Crate.antt",
        "DataType.antt",
        "Generics.antt",
        "Generics/Ending.antt",
        "Generics/GenericMethod.antt",
        "Generics/Promise.antt",
        "Goal.antt",
        "Io.antt",
        "Io/Inputs.antt",
        "Io/Known.antt",
        "Io/Models.antt",
        "Io/Owning.antt",
        "Io/Started.antt",
        "Lib.antt",
        "Linking.antt",
        "Linking/Agreeing.antt",
        "Linking/Alone.antt",
        "Linking/Bare.antt",
        "Linking/Builtins.antt",
        "Linking/Closing.antt",
        "Linking/Crates.antt",
        "Linking/Distinct.antt",
        "Linking/Executable.antt",
        "Linking/Finding.antt",
        "Linking/Headers.antt",
        "Linking/Holdings.antt",
        "Linking/InParts.antt",
        "Linking/Indexing.antt",
        "Linking/Instances.antt",
        "Linking/Launching.antt",
        "Linking/Laws.antt",
        "Linking/Loading.antt",
        "Linking/Main.antt",
        "Linking/Marking.antt",
        "Linking/Parts.antt",
        "Linking/Placing.antt",
        "Linking/Programs.antt",
        "Linking/Sorting.antt",
        "Linking/Splitting.antt",
        "Linking/Staged.antt",
        "Linking/Staged/Locals.antt",
        "Linking/Staged/Program.antt",
        "Linking/Starting.antt",
        "Linking/Statics.antt",
        "Linking/SyncStatics.antt",
        "Linking/Tables.antt",
        "Linking/ThreadLocals.antt",
        "Linking/Variants.antt",
        "Locking.antt",
        "Mode.antt",
        "Pointers.antt",
        "Program.antt",
        "Proofs.antt",
        "Proofs/Allowances.antt",
        "Proofs/Callable.antt",
        "Proofs/Calls.antt",
        "Proofs/Carrying.antt",
        "Proofs/Changing.antt",
        "Proofs/DataType.antt",
        "Proofs/Derived.antt",
        "Proofs/Effects.antt",
        "Proofs/Ending.antt",
        "Proofs/Floors.antt",
        "Proofs/Goals.antt",
        "Proofs/Handing.antt",
        "Proofs/Histories.antt",
        "Proofs/HostFacts.antt",
        "Proofs/Inherited.antt",
        "Proofs/Locking.antt",
        "Proofs/Opening.antt",
        "Proofs/OwnCalls.antt",
        "Proofs/Owning.antt",
        "Proofs/PinFields.antt",
        "Proofs/Pointers.antt",
        "Proofs/Reader.antt",
        "Proofs/Refinement.antt",
        "Proofs/Rows.antt",
        "Proofs/Sessions.antt",
        "Proofs/Settled.antt",
        "Proofs/Spec.antt",
        "Proofs/Supposing.antt",
        "Proofs/Tags.antt",
        "Proofs/ThreadLocal.antt",
        "Proofs/Triples.antt",
        "Proofs/Variance.antt",
        "Prototype.antt",
        "ReadOnly.antt",
        "Rings.antt",
        "Rows.antt",
        "Spec.antt",
        "ThisTarget.antt",
        "Use.antt",
    ),
    "RattleCoroutines": (
        "Calling.antt",
        "Frames.antt",
        "Functions.antt",
        "Labels.antt",
        "Lib.antt",
        "Proofs.antt",
        "Proofs/Fields.antt",
        "Proofs/Frames.antt",
        "Proofs/Resuming.antt",
        "Steps.antt",
        "Suspending.antt",
        "Types.antt",
    ),
    "RattleTyping": (
        "ByHand.antt",
        "Cells.antt",
        "Context.antt",
        "Context/Pieces.antt",
        "Context/Releasing.antt",
        "Context/Reserves.antt",
        "Cursor.antt",
        "Entry.antt",
        "Facts.antt",
        "Givens.antt",
        "Holder.antt",
        "Holders.antt",
        "Holders/Arrays.antt",
        "Holders/Data.antt",
        "Holders/Elements.antt",
        "Holders/Local.antt",
        "Holders/Mending.antt",
        "Holders/Objects.antt",
        "Holders/Pair.antt",
        "Holders/Part.antt",
        "Holders/Pinned.antt",
        "Holders/Reference.antt",
        "Holders/Shell.antt",
        "Items.antt",
        "Items/Copying.antt",
        "Items/Fields.antt",
        "Items/Markers.antt",
        "Items/Stages.antt",
        "Lengthening.antt",
        "Lib.antt",
        "Loans.antt",
        "Memory.antt",
        "Proofs.antt",
        "Proofs/Citations.antt",
        "Proofs/Constants.antt",
        "Proofs/Context.antt",
        "Proofs/FloatLanes.antt",
        "Proofs/Formats.antt",
        "Proofs/Holder.antt",
        "Proofs/Inherited.antt",
        "Proofs/Integers.antt",
        "Proofs/Lanes.antt",
        "Proofs/Loans.antt",
        "Proofs/Marked.antt",
        "Proofs/Reserves.antt",
        "Proofs/Scalars.antt",
        "Proofs/Variants.antt",
        "Proofs/Vectors.antt",
        "Proofs/Wide.antt",
        "Ranges.antt",
        "Relaxed.antt",
        "Rules.antt",
        "Rules/Accesses.antt",
        "Rules/Calls.antt",
        "Rules/Calls/Callees.antt",
        "Rules/Calls/Changes.antt",
        "Rules/Control.antt",
        "Rules/Elements.antt",
        "Rules/Elements/Indices.antt",
        "Rules/Elements/Repeats.antt",
        "Rules/Escapes.antt",
        "Rules/Goals.antt",
        "Rules/Lending.antt",
        "Rules/Lending/Guards.antt",
        "Rules/Lending/LentObjects.antt",
        "Rules/Lending/Pinned.antt",
        "Rules/Lending/Pins.antt",
        "Rules/Lifetimes.antt",
        "Rules/Locals.antt",
        "Rules/Marks.antt",
        "Rules/Moves.antt",
        "Rules/Objects.antt",
        "Rules/Openings.antt",
        "Rules/Operators.antt",
        "Rules/Operators/Chars.antt",
        "Rules/Operators/Wide.antt",
        "Rules/Places.antt",
        "Rules/Pointers.antt",
        "Rules/Sealing.antt",
        "Rules/Sequences.antt",
        "Rules/Shared.antt",
        "Rules/Slices.antt",
        "Rules/Stated.antt",
        "Rules/StatedFacts.antt",
        "Rules/Switches.antt",
        "Rules/Variables.antt",
        "Rules/VariantFacts.antt",
        "Rules/Vectors.antt",
        "Rules/Vectors/Arrays.antt",
        "Rules/Vectors/Lanes.antt",
        "Scalars.antt",
        "Shape.antt",
        "Shapes.antt",
        "Skeleton.antt",
        "Values.antt",
    ),
    "RattleFutures": (
        "Entering.antt",
        "Hidden.antt",
        "Lib.antt",
        "Marking.antt",
        "Members.antt",
        "Proofs.antt",
        "Proofs/Members.antt",
        "Proofs/Overlap.antt",
        "Proofs/Polling.antt",
        "Task.antt",
    ),
    "RattleGlue": (
        "Cells.antt",
        "FirstValues.antt",
        "Instances.antt",
        "Items.antt",
        "Lib.antt",
        "Linking.antt",
        "Logic.antt",
        "Logic/Claims.antt",
        "Logic/Conditions.antt",
        "Logic/Contents.antt",
        "Logic/Specs.antt",
        "Logic/Stages.antt",
        "Logic/Types.antt",
        "Logic/Types/Forms.antt",
        "Logic/Types/Markers.antt",
        "PointerMethods.antt",
        "Proofs.antt",
        "Proofs/Claims.antt",
        "Proofs/Granted.antt",
        "Proofs/HiddenPointers.antt",
        "Proofs/Lifetimes.antt",
        "Proofs/Narrowing.antt",
        "Proofs/PointerMethods.antt",
        "Proofs/Rules.antt",
        "Proofs/Tokens.antt",
        "Proofs/Upcasts.antt",
        "Reader.antt",
        "Rings.antt",
        "Shapes.antt",
    ),
    "reals": (
        "Analysis.antt",
        "Analysis/Atan.antt",
        "Analysis/Bisect.antt",
        "Analysis/Connected.antt",
        "Analysis/Continuous.antt",
        "Analysis/Cover.antt",
        "Analysis/Deriv.antt",
        "Analysis/DerivUnique.antt",
        "Analysis/Derivative.antt",
        "Analysis/Examples.antt",
        "Analysis/Exp.antt",
        "Analysis/InfiniteSum.antt",
        "Analysis/Integral.antt",
        "Analysis/Inverse.antt",
        "Analysis/Irrational.antt",
        "Analysis/Limits.antt",
        "Analysis/Log.antt",
        "Analysis/Nets.antt",
        "Analysis/Partial.antt",
        "Analysis/PartialReal.antt",
        "Analysis/Pi.antt",
        "Analysis/Power.antt",
        "Analysis/Root.antt",
        "Analysis/Rules.antt",
        "Analysis/Series.antt",
        "Analysis/Sqrt.antt",
        "Analysis/Subcover.antt",
        "Analysis/Taylor.antt",
        "Analysis/Trig.antt",
        "Dedekind.antt",
        "Dedekind/Add.antt",
        "Dedekind/AddRat.antt",
        "Dedekind/CutOrder.antt",
        "Dedekind/Embed.antt",
        "Dedekind/Inv.antt",
        "Dedekind/InvRat.antt",
        "Dedekind/Lattice.antt",
        "Dedekind/Lim.antt",
        "Dedekind/Mul.antt",
        "Dedekind/MulRat.antt",
        "Dedekind/Real.antt",
        "Dedekind/RealCut.antt",
        "Dedekind/RealField.antt",
        "Dedekind/SupLocated.antt",
        "Dedekind/SupResized.antt",
        "Dedekind/Tends.antt",
        "Field.antt",
        "Field/Approximation.antt",
        "Field/CompleteField.antt",
        "Field/FieldLaws.antt",
        "Field/RatField.antt",
        "Field/Sequence.antt",
        "Field/Size.antt",
        "Field/Solve.antt",
        "Field/Stable.antt",
        "Field/Strict.antt",
        "Field/Sum.antt",
        "Lib.antt",
        "Rational.antt",
        "Rational/Dec.antt",
        "Rational/Frac.antt",
        "Rational/Rat.antt",
        "Rational/RatFacts.antt",
        "Rational/RatLaws.antt",
        "Solver.antt",
        "Solver/Atoms.antt",
        "Solver/Examples.antt",
        "Solver/Linear.antt",
        "Solver/Order.antt",
        "Solver/Ordered.antt",
        "Solver/Poly.antt",
        "Solver/RatSolve.antt",
        "Solver/Ring.antt",
        "Theorems.antt",
    ),
    "RattleFloats": (
        "Cited.antt",
        "Code.antt",
        "Grid.antt",
        "Ieee.antt",
        "Lib.antt",
        "Ordered.antt",
        "Proofs.antt",
        "Proofs/Bounds.antt",
        "Proofs/Closest.antt",
        "Proofs/Compare.antt",
        "Proofs/ErrorFree.antt",
        "Proofs/Exact.antt",
        "Proofs/ExactSteps.antt",
        "Proofs/FloatOps.antt",
        "Proofs/Fractions.antt",
        "Proofs/Held.antt",
        "Proofs/Narrowing.antt",
        "Proofs/Patterns.antt",
        "Proofs/Polys.antt",
        "Proofs/Powers.antt",
        "Proofs/Real.antt",
        "Proofs/Results.antt",
        "Proofs/Root.antt",
        "Proofs/RoundRat.antt",
        "Proofs/Rounding.antt",
        "Proofs/Rounds.antt",
        "Proofs/Scaling.antt",
        "Proofs/Shapes.antt",
        "Proofs/Signed.antt",
        "Proofs/Sizes.antt",
        "Proofs/Sqrt.antt",
        "Proofs/Tracking.antt",
        "Proofs/Twice.antt",
        "Proofs/Using.antt",
        "Proofs/Weights.antt",
        "Proofs/Whole.antt",
        "Report.antt",
        "Rounds.antt",
        "Solve.antt",
        "Solve/Rat.antt",
        "Solve/Real.antt",
        "Solve/Reflect.antt",
        "Solve/Stated.antt",
        "Support.antt",
        "Support/Grid.antt",
        "Support/Integers.antt",
        "Support/Numbers.antt",
        "Support/Scale.antt",
        "Support/Sets.antt",
        "Tracked.antt",
        "Tracking.antt",
        "Value.antt",
    ),
    "RattleForeign": (
        "Lib.antt",
        "Linking.antt",
        "Linking/Program.antt",
        "Verified.antt",
    ),
    "RattleSwapping": (
        "Arguments.antt",
        "Bytes.antt",
        "Entries.antt",
        "Flatness.antt",
        "Forwarding.antt",
        "Layouts.antt",
        "Lib.antt",
        "Linking.antt",
        "Pieces.antt",
        "Places.antt",
        "Reading.antt",
        "Row.antt",
        "Running.antt",
        "Scalars.antt",
        "Shapes.antt",
        "Structs.antt",
        "Stub.antt",
        "Views.antt",
    ),
    "text": (
        "Lib.antt",
        "Text.antt",
        "TextBridge.antt",
        "TextBytes.antt",
        "TextEquality.antt",
        "TextExamples.antt",
        "TextFind.antt",
        "TextLaws.antt",
        "TextLemmas.antt",
        "TextPositions.antt",
        "TextStr.antt",
    ),
    "RattleChecker": (
        "Async.antt",
        "Async/Captures.antt",
        "Async/Citations.antt",
        "Async/Frames.antt",
        "Async/Framing.antt",
        "Async/Function.antt",
        "Async/Hidden.antt",
        "Async/Locking.antt",
        "Async/Lowering.antt",
        "Async/Pins.antt",
        "Async/Recursion.antt",
        "Async/Resuming.antt",
        "Async/Rules.antt",
        "Async/Sending.antt",
        "Async/States.antt",
        "Async/Steps.antt",
        "Checking.antt",
        "Contracts.antt",
        "Function.antt",
        "Function/Bodies.antt",
        "Function/Io.antt",
        "Function/Locking.antt",
        "Generics.antt",
        "Generics/ByLifetimes.antt",
        "Generics/Cycles.antt",
        "Generics/Erasing.antt",
        "Generics/Evidence.antt",
        "Generics/Families.antt",
        "Generics/Generic.antt",
        "Generics/GenericImpls.antt",
        "Generics/GenericRules.antt",
        "Generics/HigherRanked.antt",
        "Generics/Implied.antt",
        "Generics/Inherited.antt",
        "Generics/Meets.antt",
        "Generics/Openings.antt",
        "Generics/Plain.antt",
        "Generics/PlainOpened.antt",
        "Generics/Provisos.antt",
        "Generics/RankedObjects.antt",
        "Generics/Related.antt",
        "Generics/Stored.antt",
        "Generics/Tags.antt",
        "Generics/Unpromised.antt",
        "Goals.antt",
        "Goals/Accounts.antt",
        "Goals/Assuming.antt",
        "Goals/Checks.antt",
        "Goals/Constants.antt",
        "Goals/Counters.antt",
        "Goals/EachItem.antt",
        "Goals/ItemsLeft.antt",
        "Goals/Patterns.antt",
        "Goals/Splits.antt",
        "Goals/Widening.antt",
        "Hands.antt",
        "Invariant.antt",
        "Lib.antt",
        "Lowering.antt",
        "Meaning.antt",
        "Meaning/Keys.antt",
        "Meaning/Objects.antt",
        "Meaning/Pointers.antt",
        "Operators.antt",
        "Places.antt",
        "Places/Outlines.antt",
        "Places/Pinned.antt",
        "Proofs.antt",
        "Proofs/Access.antt",
        "Proofs/Async.antt",
        "Proofs/Async/Captures.antt",
        "Proofs/Async/Creating.antt",
        "Proofs/Async/Earning.antt",
        "Proofs/Async/Frames.antt",
        "Proofs/Async/Function.antt",
        "Proofs/Async/Hidden.antt",
        "Proofs/Async/Locals.antt",
        "Proofs/Async/Locking.antt",
        "Proofs/Async/Overlap.antt",
        "Proofs/Async/Pins.antt",
        "Proofs/Async/Polls.antt",
        "Proofs/Async/Residents.antt",
        "Proofs/Async/Resting.antt",
        "Proofs/Async/Results.antt",
        "Proofs/Async/Resuming.antt",
        "Proofs/Async/Sending.antt",
        "Proofs/Async/States.antt",
        "Proofs/Async/Stops.antt",
        "Proofs/Async/Threadless.antt",
        "Proofs/Constants.antt",
        "Proofs/Constants/Conditions.antt",
        "Proofs/Constants/Holding.antt",
        "Proofs/Constants/Integers.antt",
        "Proofs/Constants/Repeating.antt",
        "Proofs/Constants/Tables.antt",
        "Proofs/Constants/Wide.antt",
        "Proofs/Contracts.antt",
        "Proofs/Contracts/NamedCalls.antt",
        "Proofs/Contracts/Starred.antt",
        "Proofs/Function.antt",
        "Proofs/Function/Exits.antt",
        "Proofs/Function/Io.antt",
        "Proofs/Function/Starting.antt",
        "Proofs/Invariant.antt",
        "Proofs/Invariant/Retyping.antt",
        "Proofs/Invariant/Slots.antt",
        "Proofs/Invariant/Snapshots.antt",
        "Proofs/Invariant/Stored.antt",
        "Proofs/Keyed.antt",
        "Proofs/Locking.antt",
        "Proofs/Locking/Accounts.antt",
        "Proofs/Locking/Changes.antt",
        "Proofs/Locking/Debts.antt",
        "Proofs/Locking/Guards.antt",
        "Proofs/Locking/Held.antt",
        "Proofs/Locking/Ledger.antt",
        "Proofs/Locking/Limits.antt",
        "Proofs/Locking/Paying.antt",
        "Proofs/Locking/Returning.antt",
        "Proofs/Locking/Swaps.antt",
        "Proofs/Objects.antt",
        "Proofs/Operators.antt",
        "Proofs/Paths.antt",
        "Proofs/Paths/Footprints.antt",
        "Proofs/Paths/Ghosts.antt",
        "Proofs/Paths/Indices.antt",
        "Proofs/Paths/Narrowing.antt",
        "Proofs/Paths/Pinned.antt",
        "Proofs/Paths/Ties.antt",
        "Proofs/Paths/Visits.antt",
        "Proofs/Paths/Words.antt",
        "Proofs/Planting.antt",
        "Proofs/Planting/Pinned.antt",
        "Proofs/Readers.antt",
        "Proofs/Regions.antt",
        "Proofs/Soundness.antt",
        "Proofs/Soundness/Blocks.antt",
        "Proofs/Soundness/Checks.antt",
        "Proofs/Soundness/Loops.antt",
        "Proofs/Soundness/Scopes.antt",
        "Proofs/Steps.antt",
        "Proofs/Steps/Addresses.antt",
        "Proofs/Steps/ByHand.antt",
        "Proofs/Steps/Calls.antt",
        "Proofs/Steps/Calls/GhostCalls.antt",
        "Proofs/Steps/Calls/GhostDrops.antt",
        "Proofs/Steps/Data.antt",
        "Proofs/Steps/Drops.antt",
        "Proofs/Steps/Dyns.antt",
        "Proofs/Steps/Dyns/Boxes.antt",
        "Proofs/Steps/Dyns/HiddenFutures.antt",
        "Proofs/Steps/Dyns/Hiding.antt",
        "Proofs/Steps/Dyns/LentDyns.antt",
        "Proofs/Steps/Dyns/Opened.antt",
        "Proofs/Steps/Dyns/Openings.antt",
        "Proofs/Steps/Dyns/Reseating.antt",
        "Proofs/Steps/Escapes.antt",
        "Proofs/Steps/Facts.antt",
        "Proofs/Steps/Flags.antt",
        "Proofs/Steps/Invariants.antt",
        "Proofs/Steps/Lifetimes.antt",
        "Proofs/Steps/Moves.antt",
        "Proofs/Steps/Pins.antt",
        "Proofs/Steps/Pins/Drops.antt",
        "Proofs/Steps/Pins/Fields.antt",
        "Proofs/Steps/Pins/Whole.antt",
        "Proofs/Steps/PrivateFields.antt",
        "Proofs/Steps/Releases.antt",
        "Proofs/Steps/Replanting.antt",
        "Proofs/Steps/Retiring.antt",
        "Proofs/Steps/Scalars.antt",
        "Proofs/Steps/Sealing.antt",
        "Proofs/Steps/Shared.antt",
        "Proofs/Steps/Slices.antt",
        "Proofs/Steps/Slices/Bounds.antt",
        "Proofs/Steps/Slices/Elements.antt",
        "Proofs/Steps/Slices/InEach.antt",
        "Proofs/Steps/Slices/Indexing.antt",
        "Proofs/Steps/Slices/Lengths.antt",
        "Proofs/Steps/Slices/Lent.antt",
        "Proofs/Steps/Slices/Simd.antt",
        "Proofs/Steps/Slices/Vectors.antt",
        "Proofs/Steps/Statics.antt",
        "Proofs/Steps/Statics/StaticCode.antt",
        "Proofs/Steps/Statics/StaticObjects.antt",
        "Proofs/Steps/Wide.antt",
        "Proofs/Steps/Writes.antt",
        "Proofs/Tags.antt",
        "Proofs/Tests.antt",
        "Proofs/Turns.antt",
        "Rules.antt",
        "Rules/ByHand.antt",
        "Rules/Cases.antt",
        "Rules/Damage.antt",
        "Rules/Dyns.antt",
        "Rules/Elementwise.antt",
        "Rules/Flags.antt",
        "Rules/Joins.antt",
        "Rules/Keyed.antt",
        "Rules/StepRules.antt",
        "Rules/Wide.antt",
        "Starred.antt",
        "Steps.antt",
        "Tables.antt",
        "Terms.antt",
        "Tests.antt",
    ),
    "RattleLinuxDescriptors": (
        "Lib.antt",
        "Proofs.antt",
        "Proofs/Checking.antt",
        "Proofs/Seen.antt",
        "Proofs/Steps.antt",
        "Proofs/Streams.antt",
        "Proofs/Unique.antt",
        "Streams.antt",
        "Table.antt",
    ),
    "RattleReordering": (
        "Early.antt",
        "Lib.antt",
        "Proofs.antt",
        "Proofs/Actions.antt",
        "Proofs/Basics.antt",
        "Proofs/Claims.antt",
        "Proofs/Paired.antt",
        "Proofs/Reordered.antt",
        "Proofs/Reports.antt",
        "Proofs/Retraced.antt",
        "Proofs/Trees.antt",
        "Reports.antt",
    ),
    "RattleLinuxHost": (
        "Attributes.antt",
        "Host.antt",
        "Lib.antt",
        "Lists.antt",
        "Loading.antt",
        "Messages.antt",
        "Parameters.antt",
        "Proofs.antt",
        "Queues.antt",
        "Statics.antt",
    ),
}

def logic_root_specs(repo, verdict):
    return {name: ("external/" + repo + "+call_table+call_table/src" if place is None
                   else "external/" + repo + "/" + place)
            for name, place in LOGIC_ROOTS if verdict or name != "RattleLinuxHost"}


def check_graph_data(graph):
    targets = indexed(graph["targets"])
    fragments = indexed(graph["pathFragments"])
    artifacts = indexed(graph["artifacts"])
    sets = indexed(graph["depSetOfFiles"])

    artifact_paths, cached_inputs = {}, {}

    def artifact_path(identifier):
        identifier = int(identifier)
        if identifier in artifact_paths:
            return artifact_paths[identifier]
        fragment = int(artifacts[identifier]["pathFragmentId"])
        parts, seen = [], set()
        while fragment:
            if fragment in seen:
                raise AssertionError("cyclic graph path")
            seen.add(fragment)
            item = fragments[fragment]
            parts.append(item["label"])
            fragment = int(item.get("parentId", 0))
        path = "/".join(reversed(parts))
        artifact_paths[identifier] = path
        return path

    def input_ids(action):
        key = id(action)
        if key in cached_inputs:
            return cached_inputs[key]
        seen, pending, result = set(), list(action.get("inputDepSetIds", [])), set()
        while pending:
            identifier = int(pending.pop())
            if identifier in seen:
                continue
            seen.add(identifier)
            group = sets[identifier]
            result.update(int(value) for value in group.get("directArtifactIds", []))
            pending.extend(group.get("transitiveDepSetIds", []))
        cached_inputs[key] = result
        return result

    selected = {name: [] for name in CLAIMS}
    path_ids, produced_by = {}, {}
    for value in artifacts:
        path_ids.setdefault(artifact_path(value), []).append(value)
    for action in graph["actions"]:
        for raw_id in action.get("outputIds", []):
            identifier = int(raw_id)
            path = artifact_path(identifier)
            produced_by.setdefault(identifier, []).append(action)
            name = Path(path).name
            if name in selected:
                selected[name].append((action, identifier, path))
    if any(len(entries) != 1 for entries in selected.values()):
        raise AssertionError("missing or competing exact proof output")
    selected = {name: entries[0] for name, entries in selected.items()}
    for name, (_, identifier, path) in selected.items():
        if path_ids[path] != [identifier] or len(produced_by[identifier]) != 1:
            raise AssertionError("ambiguous selected artifact identity " + name)
    directory = Path(selected["read_test_harness.verdict"][2]).parent
    if (len(directory.parts) != 3 or directory.parts[0] != "bazel-out"
            or directory.parts[-1] != "bin" or not re.fullmatch(r"[A-Za-z0-9._+~-]+", directory.parts[1])):
        raise AssertionError("unexpected proof configuration output directory")
    for path in path_ids:
        if Path(path).name in {crate+".verdict.axioms" for crate in (*FIXTURES, "read_test_harness")}:
            raise AssertionError("unexpected declared native axiom ledger")

    def required_values(argv, flag):
        if any(arg.startswith(flag + "=") for arg in argv):
            raise AssertionError("malformed proof flag " + flag)
        values = []
        for offset, arg in enumerate(argv):
            if arg == flag:
                if offset + 1 >= len(argv) or argv[offset + 1].startswith("--"):
                    raise AssertionError("missing flag value " + flag)
                values.append(argv[offset + 1])
        return values

    def flag_value(argv, flag):
        values = required_values(argv, flag)
        if len(values) != 1:
            raise AssertionError("missing or repeated proof flag " + flag)
        return values[0]

    def exact_final_root(argv, root):
        if (flag_value(argv, "--untracked") != root
                or argv[-2:] != ["--untracked", root]
                or argv.count(root) != 1):
            raise AssertionError("root is not the final exact --untracked argument")

    def reject_selector(argv, flag):
        if any(arg == flag or arg.startswith(flag + "=") for arg in argv):
            raise AssertionError("unexpected proof selector " + flag)

    def exact_input(action, path, source=False):
        identifiers = path_ids.get(path, [])
        if len(identifiers) != 1:
            raise AssertionError("missing or competing artifact identity " + path)
        identifier = identifiers[0]
        if identifier not in input_ids(action) or (source and produced_by.get(identifier)):
            raise AssertionError("missing declared input or manufactured source " + path)
        return identifier

    def exact_producer(path, owner, mnemonic):
        identifiers = path_ids.get(path, [])
        if len(identifiers) != 1:
            raise AssertionError("missing or ambiguous exact produced artifact " + path)
        identifier = identifiers[0]
        producers = produced_by.get(identifier, [])
        if (len(producers) != 1 or producers[0]["mnemonic"] != mnemonic
                or targets[int(producers[0]["targetId"])]["label"] != owner):
            raise AssertionError("wrong pinned output producer " + path)
        return producers[0], identifier

    def require_produced_input(consumer, producer, argv):
        action, _, _ = selected[consumer]
        _, identifier, path = selected[producer]
        actual = {value for value in input_ids(action) if Path(artifact_path(value)).name == producer}
        named = [arg for arg in argv if Path(arg).name == producer]
        if actual != {identifier} or named != [path]:
            raise AssertionError("missing, competing or detached proof input " + producer)
        return path, identifier

    def contract_output(producer, suffix):
        action, _, root = selected[producer]
        path = root + suffix
        outputs = {int(value) for value in action["outputIds"]
                   if artifact_path(value) == path}
        matching = [(candidate, int(value)) for candidate in graph["actions"]
                    for value in candidate.get("outputIds", [])
                    if Path(artifact_path(value)).name == Path(path).name]
        if (len(outputs) != 1 or len(matching) != 1
                or matching[0][0] is not action or matching[0][1] not in outputs
                or path_ids[path] != [matching[0][1]]):
            raise AssertionError("missing or competing contract producer side output " + path)
        return path, next(iter(outputs))

    def require_contract_input(consumer, producer, argv, own_records):
        action, _, _ = selected[consumer]
        path, identifier = require_produced_input(consumer, producer, argv)
        if required_values(argv, "--contracts").count(path) != 1:
            raise AssertionError("contract was not named exactly once " + producer)
        actual = {path: identifier}
        for suffix in ((".below", ".records") if own_records else (".below",)):
            side, side_id = contract_output(producer, suffix)
            same_name = {value for value in input_ids(action)
                         if Path(artifact_path(value)).name == Path(side).name}
            if same_name != {side_id}:
                raise AssertionError("detached or competing contract side input " + side)
            actual[side] = side_id
        if not own_records:
            side, side_id = contract_output(producer, ".records")
            if side_id in input_ids(action) or any(
                    Path(artifact_path(value)).name == Path(side).name for value in input_ids(action)):
                raise AssertionError("other crate consumed private contract records")
        return actual

    commands, command_inputs, contract_outputs = {}, {}, {}
    compiler_identity, logic_identities, logic_roots = None, {}, {}
    logic_source_counts, logic_source_bindings, logic_source_ids = {}, {}, {}
    for name, (owner, mnemonic, step, crate, tests) in CLAIMS.items():
        action, _, output = selected[name]
        if (targets[int(action["targetId"])]["label"] != owner or action["mnemonic"] != mnemonic
                or output != str(directory / name)):
            raise AssertionError("wrong owner, mnemonic or relocated output " + name)
        outputs = [artifact_path(value) for value in action["outputIds"]]
        if outputs.count(output + ".cache") != 1 or any(path.endswith(".verdict.axioms") for path in outputs):
            raise AssertionError("missing proof cache output or unexpected declared axiom ledger")
        argv = expand_args(action)
        commands[name] = argv
        if len(argv) < 3 or argv[1] != step:
            raise AssertionError("missing or wrong proof command")
        executable = Path(argv[0])
        if (executable.name != "rattle" or executable.parent.parent != directory / "external"
                or not re.fullmatch(r"rattle(?:[+~][A-Za-z0-9._+~-]*)?", executable.parent.name)):
            raise AssertionError("unexpected pinned compiler path")
        actual_inputs = {str(executable): exact_input(action, str(executable))}
        identity = (str(executable), actual_inputs[str(executable)])
        if compiler_identity is None:
            compiler_identity = identity
        if identity != compiler_identity:
            raise AssertionError("selected actions disagree on the pinned compiler")
        if (flag_value(argv, "--crate-name") != crate or flag_value(argv, "--output") != output
                or argv.count("--tests") != int(tests) or any(arg.startswith("--tests=") for arg in argv)):
            raise AssertionError("wrong crate, output or test theorem selection")
        for selector in ("--unproved", "--unproved-module", "--if-io-tests", "--sliced", "--axiom", "--fallback", "--codegen-interface", "--only", "--trial", "--records", "--mir", "--no-callees"):
            reject_selector(argv, selector)
        if step == "verdict":
            if argv.count("--no-fallback") != 1 or any(arg.startswith("--no-fallback=") for arg in argv):
                raise AssertionError("native verdict did not use explicit no-fallback")
        else:
            reject_selector(argv, "--no-fallback")
        roots = required_values(argv, "--logic")
        expected_roots = logic_root_specs(executable.parent.name, step == "verdict")
        observed = {}
        for value in roots:
            root_name, separator, root_path = value.partition("=")
            if not separator or root_name not in expected_roots or root_name in observed:
                raise AssertionError("unexpected, repeated or malformed named logic root for "
                                     + name + "; count " + str(len(roots))
                                     + ", expected " + str(len(expected_roots)))
            if root_path != expected_roots[root_name]:
                # No arbitrary argv values in a failed graph diagnostic.
                # Only a pinned name, selected role, and safe path class.
                repo = executable.parent.name
                if root_path.startswith("external/" + repo + "/"):
                    kind = "compiler repository, wrong root"
                elif re.fullmatch(r"external/" + re.escape(repo) + r"\+call_table[0-9]*\+call_table/src",
                                  root_path):
                    kind = "call_table generated repository naming mismatch"
                elif root_path.startswith("external/" + repo + "+"):
                    kind = "other compiler generated repository"
                else:
                    kind = "unexpected root path class"
                raise AssertionError("wrong pinned logic root for " + name + ": " + root_name
                                     + " (" + kind + ")")
            observed[root_name] = root_path
        if observed != expected_roots:
            missing = sorted(set(expected_roots) - set(observed))
            raise AssertionError("missing pinned named logic roots for " + name + ": " + ", ".join(missing))
        # logic.bzl combines each layer after its base with ordered dicts;
        # _prover_action emits roots.items() in that dependency order.
        if list(observed) != list(expected_roots):
            raise AssertionError("wrong pinned named logic root order for " + name)
        # Bind the complete immutable pinned source inventory at every
        # named root, including generated RattleCallTable; no merely one
        # witness per root, no missing nested source or synthetic substitute.
        root_counts, bound_direct = {}, []
        selected_logic = set()
        for root_name, root_path in expected_roots.items():
            paths = tuple(root_path+"/"+rel for rel in PINNED_LOGIC_SOURCES[root_name])
            ids = {exact_input(action,path,source=True) for path in paths}
            if len(ids)!=len(paths) or ids.intersection(selected_logic):
                raise AssertionError("ambiguous complete pinned logical source identity")
            selected_logic |= ids
            root_counts[root_name]=len(paths)
            bound_direct.extend((root_name,path,exact_input(action,path,source=True)) for path in paths)
        if len(selected_logic)!=(1759 if step=="verdict" else 1749):
            raise AssertionError("wrong complete selected logical source count")
        # Constant for this exact selected compiler; do not reconstruct 42 roots per input ID.
        logic_prefixes = tuple(place + "/" for place in logic_root_specs(executable.parent.name, True).values())
        actual_logic = {identifier for identifier in input_ids(action)
                        if artifact_path(identifier).endswith(".antt")
                        and artifact_path(identifier).startswith(logic_prefixes)}
        if selected_logic!=actual_logic:
            raise AssertionError("extra or detached pinned logic source")
        logic_source_ids[name]=selected_logic
        logic_source_counts[name]=root_counts
        logic_source_bindings[name]=hashlib.sha256(
            json.dumps(sorted(bound_direct),separators=(",",":")).encode()).hexdigest()
        if logic_roots.setdefault(step == "verdict", roots) != roots:
            raise AssertionError("selected actions disagree on named logic roots")
        logic = executable.parent / "bazel"
        for flag, path in (
                ("--checked-logic", logic / ("checked_linux_logic" if step == "verdict" else "checked_logic")),
                ("--logic-hashes", logic / ("linux_logic.hashes" if step == "verdict" else "logic.hashes"))):
            if flag_value(argv, flag) != str(path):
                raise AssertionError("wrong checked logic or hash input " + flag)
            actual_inputs[str(path)] = exact_input(action, str(path))
            identity = (str(path), actual_inputs[str(path)])
            if logic_identities.setdefault((step == "verdict", flag), identity) != identity:
                raise AssertionError("selected actions disagree on checked logic")

        if step == "theorem":
            if crate == "atuin_postgres_records":
                exact_final_root(argv, "src/lib.rt")
                for path in REPOSITORY_SOURCES + TEST_SOURCES:
                    actual_inputs[path] = exact_input(action, path, source=True)
            else:
                sources = FIXTURE_SOURCES.get(crate, ("external/" + executable.parent.name + "/bazel/harness/plain.rt", "external/" + executable.parent.name + "/bazel/harness/protocol.rt"))
                exact_final_root(argv, sources[0])
                for path in sources:
                    actual_inputs[path] = exact_input(action, path, source=True)
                if crate in FIXTURE_SOURCES:
                    observed_sources = {artifact_path(value) for value in input_ids(action)
                                        if artifact_path(value).startswith("tests/") and artifact_path(value).endswith(".rt")}
                    if observed_sources != set(sources):
                        raise AssertionError("wrong exact fixture source set")
        elif step == "contracts":
            # The pinned shared/test contracts action reads sources and specs.
            # Unlike the theorem, it need not name proofs/Lib.antt.
            exact_final_root(argv, "src/lib.rt")
            for path in REPOSITORY_SOURCES + TEST_SOURCES:
                actual_inputs[path] = exact_input(action, path, source=True)
            contract_outputs[name] = dict(contract_output(name, suffix)
                                          for suffix in (".below", ".records", ".layouts"))
        # The pinned rattle_library and rattle_binary _defaults both glob
        # this package's sole proofs/Lib.antt. The real read_fixture BUILD
        # does not override proofs, while _harness explicitly uses [].
        # No package specs, lemmas or Impls exist; contracts/typing/verdict
        # must not name or directly consume a local AnTT source.
        local_proof = "proofs/Lib.antt"
        expected_antt = ["Lib.antt=" + local_proof] if (
            step == "theorem" and crate in ("atuin_postgres_records", *PROOF_FIXTURES)) else []
        if required_values(argv, "--antt") != expected_antt or required_values(argv, "--spec"):
            raise AssertionError("wrong exact local AnTT source selection for " + name)
        expected_antt_ids = set()
        if expected_antt:
            identifier = exact_input(action, local_proof, source=True)
            actual_inputs[local_proof] = identifier
            expected_antt_ids.add(identifier)

        def own_antt(path):
            return path.startswith(("proofs/", "specs/", "lemmas/")) and path.endswith(".antt")

        named_antt = []
        for offset, arg in enumerate(argv):
            if own_antt(arg):
                raise AssertionError("bare local AnTT source argument for " + name)
            _, separator, path = arg.partition("=")
            if separator and own_antt(path):
                if offset == 0 or argv[offset - 1] != "--antt" or arg not in expected_antt:
                    raise AssertionError("incorrectly selected local AnTT source for " + name)
                named_antt.append(arg)
        declared_antt_ids = {identifier for identifier in input_ids(action)
                             if own_antt(artifact_path(identifier))}
        if named_antt != expected_antt or declared_antt_ids != expected_antt_ids:
            raise AssertionError("unselected or detached declared local AnTT source for " + name)

        specs = interface_specs(directory, executable.parent.name, crate, step)
        interfaces = required_values(argv, "--interface")
        interface_words = [arg for arg in argv if Path(arg).name.endswith(".rti")]
        if (interfaces != [path for path, _ in specs] or interfaces != interface_words
                or any(offset == 0 or argv[offset - 1] != "--interface"
                       for offset, arg in enumerate(argv) if Path(arg).name.endswith(".rti"))):
            raise AssertionError("wrong ordered direct source interfaces")
        interface_ids = {value for value in input_ids(action) if artifact_path(value).endswith(".rti")}
        expected_ids = set()
        for path, owner in specs:
            identifier = exact_input(action, path)
            producers = produced_by.get(identifier, [])
            if (len(producers) != 1 or producers[0]["mnemonic"] != "RattleInterface"
                    or targets[int(producers[0]["targetId"])]["label"] != owner):
                raise AssertionError("wrong exact pinned interface producer")
            actual_inputs[path] = identifier
            expected_ids.add(identifier)
        if len(expected_ids) != len(specs) or interface_ids != expected_ids:
            raise AssertionError("named and declared direct interfaces disagree")
        command_inputs[name] = actual_inputs

    for consumer, producer in (("atuin_postgres_records.typing", "atuin_postgres_records.theorem"),
                               ("read_test_harness.verdict", "atuin_postgres_records.tests.linked-theorem"),
                               ("read_test_harness.verdict", "read_test_harness.theorem"),
                               ("atuin_postgres_records.tests.linked-theorem", "atuin_postgres_records.tests.contracts"),
                               *((fixture+".verdict", dependency) for fixture in FIXTURES
                                 for dependency in ("atuin_postgres_records.typing", fixture+".theorem"))):
        path, identifier = require_produced_input(consumer, producer, commands[consumer])
        command_inputs[consumer][path] = identifier
    # The pinned shared theorem and linked test theorem read their own
    # contracts, passed-on witness, and private records. Dependent program
    # theorems instead read only the direct dependency contract/passed-on
    # witness. These paths/IDs must come from the exact selected producer.
    for consumer, producer, own_records in (
            ("atuin_postgres_records.theorem", "atuin_postgres_records.contracts", True),
            ("atuin_postgres_records.tests.linked-theorem", "atuin_postgres_records.tests.contracts", True),
            ("read_test_harness.theorem", "atuin_postgres_records.tests.contracts", False),
            *((fixture+".theorem", "atuin_postgres_records.contracts", False) for fixture in FIXTURES)):
        command_inputs[consumer].update(require_contract_input(
            consumer, producer, commands[consumer], own_records))

    local_contracts = ("atuin_postgres_records.contracts", "atuin_postgres_records.tests.contracts")
    reads = {
        "atuin_postgres_records.theorem": (local_contracts[0], (".below", ".records")),
        "atuin_postgres_records.tests.linked-theorem": (local_contracts[1], (".below", ".records")),
        "read_test_harness.theorem": (local_contracts[1], (".below",)),
        **{fixture+".theorem": (local_contracts[0], (".below",)) for fixture in FIXTURES},
    }
    # Resolve actual compiler and checked logic makers. The pinned root
    # BUILD's :bootstrapped genrule copies pre-existing build/rattle; this
    # is compiler identity/declared source evidence, not proof of compiler
    # bootstrapping. logic.bzl run_shell uses Bazel's default Action mnemonic;
    # proofs.bzl checked_logic explicitly emits RattleLogic.
    repo = Path(compiler_identity[0]).parent.name
    compiler, compiler_id = compiler_identity
    compiler_action, actual_compiler_id = exact_producer(
        compiler, "@@" + repo + "//:bootstrapped", "Genrule")
    source = "external/" + repo + "/build/rattle"
    source_id = exact_input(compiler_action, source, source=True)
    if compiler_id != actual_compiler_id:
        raise AssertionError("compiler input is detached from its maker")
    makers = [{"owner": "@@" + repo + "//:bootstrapped", "mnemonic": "Genrule",
               "path": compiler, "id": compiler_id, "declared_inputs": {source: source_id}}]
    if [int(i) for i in compiler_action["outputIds"]]!=[compiler_id] or compiler_id in input_ids(compiler_action):
        raise AssertionError("wrong exact pinned compiler producer output")
    base_hash = None
    hash_ids, closures = {}, {}
    logic_dir = directory / "external" / repo / "bazel"
    roots=logic_root_specs(repo,True)
    external_logic_prefixes = tuple(place + "/" for place in roots.values())
    names=tuple(roots)
    if (len(names)!=42 or names[15]!="RattleRoutines" or names[16]!="RattleCallTable"
            or names[36]!="RattleSwapping" or names[37]!="text"
            or names[40]!="RattleReordering" or names[41]!="RattleLinuxHost"):
        raise AssertionError("wrong pinned logical source stage partition")
    inherited=set()
    for label,stage_names,added,total in (("compiler_logic",names[:16],494,494),
            ("stated_logic",names[16:37],1017,1511),("logic",names[37:41],238,1749),
            ("linux_logic",names[41:],10,1759)):
        path=str(logic_dir/(label+".hashes"))
        owner="@@"+repo+"//bazel:"+label
        producer,identifier=exact_producer(path,owner,"Action")
        if [int(i) for i in producer["outputIds"]]!=[identifier] or identifier in input_ids(producer):
            raise AssertionError("wrong exact hash output producer")
        script="external/"+repo+"/bazel/hash_library.sh"
        actual={script:exact_input(producer,script,source=True)}
        commands_for_stage=[]
        if base_hash is not None:
            base_path,base_id=base_hash
            if exact_input(producer,base_path)!=base_id:
                raise AssertionError("detached exact hash predecessor")
            actual[base_path]=base_id
            commands_for_stage.append("cat "+base_path)
        current=set()
        for root in stage_names:
            place=roots[root]
            rel=PINNED_LOGIC_SOURCES[root]
            ids={exact_input(producer,place+"/"+name,source=True) for name in rel}
            if len(ids)!=len(rel) or current.intersection(ids):
                raise AssertionError("competing pinned logical hash source")
            current |= ids
            commands_for_stage.append("bash "+script+" "+root+" '"+place+"' "+" ".join(rel))
        shell="set -e\nexec > "+path+"\n"+"\n".join(commands_for_stage)
        if len(shell)>64000 or expand_args(producer)!=["/bin/bash","-c",shell]:
            raise AssertionError("wrong exact ordered logical hash shell")
        if (input_ids(producer)!=current|set(actual.values()) or current.intersection(inherited)
                or len(current)!=added):
            raise AssertionError("wrong complete logical hash input closure")
        inherited |= current
        if len(inherited)!=total:
            raise AssertionError("wrong cumulative logical source count")
        makers.append({"owner":owner,"mnemonic":"Action","path":path,"id":identifier,
            "declared_inputs":actual,"sources_count":len(current),"cumulative_sources_count":len(inherited),
            "source_ids_sha256":hashlib.sha256(json.dumps(sorted(current)).encode()).hexdigest(),
            "arguments_sha256":hashlib.sha256(json.dumps(expand_args(producer),separators=(",",":")).encode()).hexdigest()})
        base_hash=(path,identifier)
        hash_ids[label]=base_hash
        if label in ("logic","linux_logic"):
            closures[label=="linux_logic"]=set(inherited)
    prior_checked=None
    for is_linux,label,hashes_label in ((False,"checked_logic","logic"),(True,"checked_linux_logic","linux_logic")):
        path=str(logic_dir/label)
        owner="@@"+repo+"//bazel:"+label
        producer,identifier=exact_producer(path,owner,"RattleLogic")
        hash_path,hash_id=hash_ids[hashes_label]
        if ([int(i) for i in producer["outputIds"]]!=[identifier]
                or exact_input(producer,compiler)!=compiler_id or exact_input(producer,hash_path)!=hash_id
                or logic_identities[(is_linux,"--checked-logic")]!=(path,identifier)
                or logic_identities[(is_linux,"--logic-hashes")]!=(hash_path,hash_id)):
            raise AssertionError("detached exact checked logic maker")
        actual={compiler:compiler_id,hash_path:hash_id}
        shell_lines=["set -e"]
        if prior_checked is not None:
            base_path,base_id=prior_checked
            if exact_input(producer,base_path)!=base_id:
                raise AssertionError("detached checked logic base")
            actual[base_path]=base_id
            shell_lines.extend(["cp -RL "+base_path+"/. "+path,"chmod -R u+w "+path])
        shell_lines.append('exec '+compiler+' "$@"')
        named=logic_root_specs(repo,is_linux)
        words=[word for root,place in named.items() for word in ("--logic",root+"="+place)]
        expected=["/bin/bash","-c","\n".join(shell_lines),"","logic","--crate-name",label,
            "--output",path,"--threads","12","--logic-hashes",hash_path]+words
        sources={exact_input(producer,place+"/"+rel,source=True) for root,place in named.items()
                 for rel in PINNED_LOGIC_SOURCES[root]}
        if (expand_args(producer)!=expected or sources!=closures[is_linux]
                or input_ids(producer)!=sources|set(actual.values())):
            raise AssertionError("wrong exact checked logic shell, ordered argv or complete input closure")
        makers.append({"owner":owner,"mnemonic":"RattleLogic","path":path,"id":identifier,
            "declared_inputs":actual,"sources_count":len(sources),
            "source_ids_sha256":hashlib.sha256(json.dumps(sorted(sources)).encode()).hexdigest(),
            "arguments_sha256":hashlib.sha256(json.dumps(expected,separators=(",",":")).encode()).hexdigest()})
        prior_checked=(path,identifier)
    for name in CLAIMS:
        if logic_source_ids[name]!=closures[CLAIMS[name][2]=="verdict"]:
            raise AssertionError("selected action detached from complete checked logic closure")
    # Bind every declared primary contracts input to one adjacent selector
    # in exact argument order, and vice versa, including every external
    # dependency. Side files are declared inputs, never named arguments.
    external_contract_closure={}
    for name, argv in commands.items():
        action, _, _ = selected[name]
        inputs = input_ids(action)
        names = required_values(argv, "--contracts")
        step, crate = CLAIMS[name][2:4]
        output = selected[name][2]
        # The producer's own exact output is not an input. Its single
        # --output selector and path were checked above. Every other
        # .contracts word must still be a unique adjacent input selector.
        own_output_word = argv.index("--output") + 1 if step == "contracts" else -1
        # The producer's validated output role is excluded from both the
        # general primary scan and the per-local-contract input-word scan.
        # Keep every other word, including malformed repetitions, visible.
        input_words = [arg for offset, arg in enumerate(argv) if offset != own_output_word]
        positions = [offset for offset, arg in enumerate(argv)
                     if arg.endswith(".contracts") and offset != own_output_word]
        primary_words = [argv[offset] for offset in positions]
        if (len(names) != len(set(names)) or primary_words != names
                or any(offset < 1 or argv[offset - 1] != "--contracts" for offset in positions)
                or (step == "contracts" and argv.count(output) != 1)):
            raise AssertionError("primary contracts must be named once as ordered adjacent --contracts values")
        if any(".contracts." in Path(arg).name for arg in argv):
            raise AssertionError("contracts side artifact must not be a command argument")
        actual_primary = {value for value in inputs if artifact_path(value).endswith(".contracts")}
        named_primary = {exact_input(action, path) for path in names}
        if len(named_primary) != len(names) or named_primary != actual_primary:
            raise AssertionError("named and declared primary contracts disagree")
        external = external_contract_specs(directory, repo, crate, step)
        own = reads.get(name)
        expected_primary = set(external)
        if own is not None:
            expected_primary.add(selected[own[0]][2])
        if set(names) != expected_primary:
            raise AssertionError("missing or unexpected pinned standard/direct/transitive/local contract set")
        expected_sides = set()
        for path, owner in external.items():
            identifier = exact_input(action, path)
            producers = produced_by.get(identifier, [])
            if (len(producers) != 1 or producers[0]["mnemonic"] != "RattleContracts"
                    or targets[int(producers[0]["targetId"])]["label"] != owner):
                raise AssertionError("wrong exact pinned external contracts producer")
            producer = producers[0]
            if path not in external_contract_closure:
                args=expand_args(producer)
                if (args[:2]!=[compiler,"contracts"] or exact_input(producer,compiler)!=compiler_id
                        or flag_value(args,"--output")!=path or flag_value(args,"--crate-name")!=Path(path).stem
                        or flag_value(args,"--checked-logic")!=str(logic_dir/"checked_logic")
                        or flag_value(args,"--logic-hashes")!=str(logic_dir/"logic.hashes")
                        or exact_input(producer,str(logic_dir/"checked_logic"))!=logic_identities[(False,"--checked-logic")][1]
                        or exact_input(producer,str(logic_dir/"logic.hashes"))!=hash_ids["logic"][1]
                        or required_values(args,"--logic")!=[root+"="+place for root,place in logic_root_specs(repo,False).items()]):
                    raise AssertionError("detached pinned external contract logical maker")
                # None of the pinned contract producers accepts theorem
                # slicing or unproved-module selection. The admitted actual
                # standard exceptions apply only to their theorem step.
                for forbidden in ("--axiom","--fallback","--no-fallback","--if-io-tests","--only","--trial",
                                  "--unproved","--unproved-module","--sliced","--records","--mir","--no-callees",
                                  "--tests","--feature","--env","--no-debug-assertions","--processor","--edition"):
                    reject_selector(args,forbidden)
                expected_logic={exact_input(producer,place+"/"+rel,source=True)
                                for root,place in logic_root_specs(repo,False).items()
                                for rel in PINNED_LOGIC_SOURCES[root]}
                observed_logic={i for i in input_ids(producer) if artifact_path(i).endswith(".antt")
                                and artifact_path(i).startswith(external_logic_prefixes)}
                if expected_logic!=closures[False] or observed_logic!=expected_logic:
                    raise AssertionError("wrong complete external contract logical source inventory")
                expected_outputs={identifier}
                for suffix in (".below",".records",".layouts",".cache"):
                    side_ids=path_ids.get(path+suffix,[])
                    if len(side_ids)!=1 or produced_by.get(side_ids[0])!=[producer]:
                        raise AssertionError("detached exact external contract output side")
                    expected_outputs.add(side_ids[0])
                if (len(producer["outputIds"])!=len(expected_outputs)
                        or set(map(int,producer["outputIds"]))!=expected_outputs
                        or expected_outputs.intersection(input_ids(producer))):
                    raise AssertionError("wrong exact external contract output inventory")
                external_contract_closure[path]=identifier
            # Every consumed source contract carries .below. Shared typing
            # consumes .layouts instead. Other crates' private .records
            # are never inputs to these selected actions.
            side_path = path + (".layouts" if step == "typing" else ".below")
            side_id = exact_input(action, side_path)
            side_producers = produced_by.get(side_id, [])
            if len(side_producers) != 1 or side_producers[0] is not producer:
                raise AssertionError("detached pinned external contract side producer")
            command_inputs[name].update({path: identifier, side_path: side_id})
            expected_sides.add(side_id)
        if own is not None:
            for suffix in own[1]:
                path, identifier = contract_output(own[0], suffix)
                expected_sides.add(identifier)
        actual_sides = {value for value in inputs if ".contracts." in Path(artifact_path(value)).name}
        if actual_sides != expected_sides:
            raise AssertionError("missing or unexpected contracts side or other crate's private records")
        expected = reads.get(name)
        for contract in local_contracts:
            artifacts_here = {selected[contract][2]: selected[contract][1], **contract_outputs[contract]}
            for path, identifier in artifacts_here.items():
                suffix = path.removeprefix(selected[contract][2])
                needed = expected is not None and expected[0] == contract and (not suffix or suffix in expected[1])
                actual = {value for value in inputs if Path(artifact_path(value)).name == Path(path).name}
                named = [arg for arg in input_words if Path(arg).name == Path(path).name]
                if (actual != ({identifier} if needed else set())
                        or named != ([path] if needed and not suffix else [])
                        or names.count(path) != int(needed and not suffix)):
                    raise AssertionError("missing, competing or unexpected local contracts or side input")
                if needed:
                    command_inputs[name][path] = identifier
        # This root has no specs/ inputs. Own generated contracts must be
        # absent from the nonlinked test theorem and all other nonconsumers.
        if required_values(argv, "--spec"):
            raise AssertionError("unexpected root spec selection")
    # Complete native closure: each actual selected theorem and body must
    # appear once in the exact pinned dependency postorder, with its own
    # real producer, source/interface/codegen identities and declared ID.
    def strict_words(argv,allowed,booleans,role):
        words,cursor=[],2
        while cursor<len(argv):
            arg=argv[cursor];cursor+=1
            if not arg.startswith("-"):
                words.append(arg);continue
            if arg not in allowed:
                raise AssertionError("unexpected exact selected proof option "+role)
            if arg not in booleans:
                if cursor==len(argv) or argv[cursor].startswith("-"):
                    raise AssertionError("missing exact selected proof option value "+role)
                cursor+=1
        return words

    def unique_output(action,path):
        ids=path_ids.get(path,[])
        if len(ids)!=1 or produced_by.get(ids[0])!=[action]:
            raise AssertionError("missing or competing exact output producer")
        return ids[0]

    native_faces={}
    complete_crates=tuple(dict.fromkeys(crate for program in (*FIXTURES,"read_test_harness")
                                        for crate in native_crates(program)))
    def face(crate,step):
        prefix=native_prefix(directory,repo,crate)
        name,tests,root,sources,deps,standard=native_source_role(directory,repo,crate)
        extension,sideflag,sideext,mnemonic=((".rti","--codegen-output",".rtc","RattleInterface")
                                    if step=="interface" else (".rtb","--export-output",".rtg","RattleBodies"))
        path=prefix+extension
        producer,identifier=exact_producer(path,native_owner(repo,crate),mnemonic)
        argv=expand_args(producer)
        side=prefix+sideext
        side_id=unique_output(producer,side)
        allowed={"--crate-name","--library-crates","--threads","--output","--tests",
                 "--interface","--codegen-interface",sideflag}
        if (argv[:2]!=[compiler,step] or exact_input(producer,compiler)!=compiler_id
                or strict_words(argv,allowed,{"--tests"},crate+step)!=[root] or argv[-1]!=root
                or flag_value(argv,"--output")!=path or flag_value(argv,sideflag)!=side
                or flag_value(argv,"--crate-name")!=name
                or not re.fullmatch(r"[1-9][0-9]*",flag_value(argv,"--threads"))
                or required_values(argv,"--library-crates")!=([name] if standard else [])
                or argv.count("--tests")!=int(tests) or argv.count(path)!=1 or argv.count(side)!=1
                or len(producer["outputIds"])!=2 or set(map(int,producer["outputIds"]))!={identifier,side_id}):
            raise AssertionError("wrong exact native source-face producer")
        expected_sources={exact_input(producer,p,source=True) for p in sources}
        if len(expected_sources)!=len(sources):
            raise AssertionError("competing native source-face inputs")
        interfaces={}; expected_inputs=expected_sources|{compiler_id}
        for flag,ext in (("--interface",".rti"),("--codegen-interface",".rtc")):
            paths=[native_prefix(directory,repo,dep)+ext for dep in deps]
            words=[(offset,arg) for offset,arg in enumerate(argv)
                   if arg.endswith(ext) and arg not in (path,side)]
            if (required_values(argv,flag)!=paths or [word for _,word in words]!=paths
                    or any(not offset or argv[offset-1]!=flag for offset,_ in words)):
                raise AssertionError("wrong exact adjacent native source interface selector")
            for dep,dep_path in zip(deps,paths):
                maker,dep_id=exact_producer(native_prefix(directory,repo,dep)+".rti",native_owner(repo,dep),"RattleInterface")
                bound=dep_id if ext==".rti" else unique_output(maker,dep_path)
                if exact_input(producer,dep_path)!=bound:
                    raise AssertionError("detached native source interface identity")
                interfaces[dep_path]=bound
                expected_inputs.add(bound)
        if input_ids(producer)!=expected_inputs or {identifier,side_id}.intersection(expected_inputs):
            raise AssertionError("wrong complete native source-face input inventory")
        return {"path":path,"id":identifier,"side":side,"side_id":side_id,
                "source_count":len(sources),"source_ids_sha256":hashlib.sha256(json.dumps(sorted(expected_sources)).encode()).hexdigest(),
                "direct_interfaces":interfaces}

    for crate in complete_crates:
        native_faces[crate]={"interface":face(crate,"interface"),"body":face(crate,"bodies")}
        if native_faces[crate]["interface"]["source_ids_sha256"]!=native_faces[crate]["body"]["source_ids_sha256"]:
            raise AssertionError("detached body/interface source inventories")

    external_common={"--crate-name","--output","--threads","--logic","--logic-hashes","--checked-logic"}


    def external_proof(path,owner,mnemonic,crate,step,standard=False):
        maker,identifier=exact_producer(path,owner,mnemonic)
        argv=expand_args(maker)
        checked=str(logic_dir/"checked_logic");hash_path=str(logic_dir/"logic.hashes")
        if (argv[:2]!=[compiler,step] or exact_input(maker,compiler)!=compiler_id
                or flag_value(argv,"--output")!=path or flag_value(argv,"--crate-name")!=crate
                or flag_value(argv,"--checked-logic")!=checked or flag_value(argv,"--logic-hashes")!=hash_path
                or required_values(argv,"--logic")!=[root+"="+place for root,place in logic_root_specs(repo,False).items()]
                or exact_input(maker,checked)!=logic_identities[(False,"--checked-logic")][1]
                or exact_input(maker,hash_path)!=hash_ids["logic"][1]):
            raise AssertionError("detached exact external native theorem maker")
        for flag in ("--axiom","--fallback","--no-fallback","--if-io-tests","--only","--trial",
                     "--unproved","--records","--mir","--no-callees","--tests",
                     "--feature","--env","--no-debug-assertions","--processor","--edition"):
            reject_selector(argv,flag)
        if standard:
            # Standard library has genuine upstream sliced theorem faces
            # and the exact named unproved modules below, not arbitrary
            # additions. No such annotations exist in optional packages.
            if (argv.count("--sliced")!=1 or any(arg.startswith("--sliced=") for arg in argv)
                    or required_values(argv,"--unproved-module")!=list(STD_UNPROVED.get(crate,()))):
                raise AssertionError("wrong pinned standard theorem proof selection")
        else:
            for flag in ("--unproved-module","--sliced"):
                reject_selector(argv,flag)
            if flag_value(argv,"--threads")!="12":
                raise AssertionError("wrong pinned optional proof thread selection")
        source_ids={exact_input(maker,place+"/"+rel,source=True)
                    for root,place in logic_root_specs(repo,False).items() for rel in PINNED_LOGIC_SOURCES[root]}
        if source_ids!=closures[False] or {i for i in input_ids(maker) if artifact_path(i).endswith(".antt")
                and artifact_path(i).startswith(external_logic_prefixes)}!=source_ids:
            raise AssertionError("wrong external theorem checked logical source closure")
        cache=unique_output(maker,path+".cache")
        if len(maker["outputIds"])!=2 or set(map(int,maker["outputIds"]))!={identifier,cache} or {identifier,cache}.intersection(input_ids(maker)):
            raise AssertionError("wrong exact external theorem output inventory")
        return maker,identifier,argv,source_ids|{compiler_id,logic_identities[(False,"--checked-logic")][1],hash_ids["logic"][1]}

    def optional_contracts(maker,argv,crates,own=None,typing=False):
        paths=[native_prefix(directory,repo,crate)+".contracts" for crate in crates]
        if own is not None: paths.append(native_prefix(directory,repo,own)+".contracts")
        named=required_values(argv,"--contracts")
        words=[(offset,arg) for offset,arg in enumerate(argv) if arg.endswith(".contracts")]
        if (set(named)!=set(paths) or len(named)!=len(paths) or [arg for _,arg in words]!=named
                or any(not offset or argv[offset-1]!="--contracts" for offset,_ in words)
                or any(".contracts." in Path(arg).name for arg in argv)):
            raise AssertionError("wrong exact optional theorem contract selectors")
        result={};side_ids=set()
        for path in paths:
            crate=Path(path).stem
            producer,identifier=exact_producer(path,native_owner(repo,crate),"RattleContracts")
            if external_contract_closure.get(path)!=identifier or exact_input(maker,path)!=identifier:
                raise AssertionError("wrong exact optional theorem contract producer")
            result[path]=identifier
            sides=((".layouts",) if typing else (".below",".records") if own==crate else (".below",))
            for suffix in sides:
                side=path+suffix
                expected=unique_output(producer,side)
                if exact_input(maker,side)!=expected:
                    raise AssertionError("wrong optional theorem contract side producer")
                result[side]=expected;side_ids.add(expected)
        actual_primary={i for i in input_ids(maker) if artifact_path(i).endswith(".contracts")}
        actual_sides={i for i in input_ids(maker) if ".contracts." in Path(artifact_path(i)).name}
        if actual_primary!={result[path] for path in paths} or actual_sides!=side_ids:
            raise AssertionError("wrong complete optional theorem contract side inputs")
        return result

    ext_theorems={}
    optional_typing_evidence={}
    for crate in STD_ORDER:
        path,owner,mnemonic=native_theorem_spec(directory,repo,crate)
        maker,identifier,argv,expected=external_proof(path,owner,mnemonic,crate,"theorem",True)
        ext_theorems[crate]=(path,identifier)

    for crate in PACKAGE_ORDER:
        # The optional libraries are ordinary shared, unsliced crates.
        # Their typing result reads that same crate's actual theorem and
        # all required dependency contracts/layouts; its theorem in turn
        # reads its own exact contract, below and records from its producer.
        prefix=native_prefix(directory,repo,crate)
        owner=native_owner(repo,crate)
        theorem_path=prefix+".theorem"
        theorem,theorem_id,theorem_args,theorem_inputs=external_proof(theorem_path,owner,"RattleTheorem",crate,"theorem")
        root_name,tests,root,sources,deps,standard=native_source_role(directory,repo,crate)
        # The optional packages' direct deps and the complete standard
        # closure are pinned in their actual BUILD. Codec additionally
        # depends on Fang and Fang UUID; all of those depend only on std.
        below=(*STD_ORDER,"fang","fang_uuid") if crate=="atuin_record_codec" else STD_ORDER
        allowed=external_common|{"--interface","--codegen-interface","--contracts","--antt","--untracked"}
        if (strict_words(theorem_args,allowed,set(),crate+" theorem")
                or theorem_args[-2:]!=["--untracked",root] or flag_value(theorem_args,"--untracked")!=root):
            raise AssertionError("wrong optional own theorem source or options")
        source_ids={exact_input(theorem,p,source=True) for p in sources}
        theorem_inputs |= source_ids
        for flag,extension in (("--interface",".rti"),("--codegen-interface",".rtc")):
            selected_deps=deps if flag=="--interface" or crate=="fang_postgres" else ()
            paths=[native_prefix(directory,repo,dep)+extension for dep in selected_deps]
            actual_words=[(offset,arg) for offset,arg in enumerate(theorem_args) if arg.endswith(extension)]
            if (required_values(theorem_args,flag)!=paths or [word for _,word in actual_words]!=paths
                    or any(not offset or theorem_args[offset-1]!=flag for offset,_ in actual_words)):
                raise AssertionError("wrong exact optional theorem interface selectors")
            for dep,path in zip(selected_deps,paths):
                face=native_faces[dep]["interface"]
                expected=face["id"] if extension==".rti" else face["side_id"]
                if exact_input(theorem,path)!=expected:
                    raise AssertionError("detached optional theorem direct interface")
                theorem_inputs.add(expected)
        proof_paths=["external/"+crate+"+/"+rel for rel in OPTIONAL_PROOFS[crate]]
        proof_names=[rel.removeprefix("proofs/")+"="+path for rel,path in zip(OPTIONAL_PROOFS[crate],proof_paths)]
        named_antt=[(offset,arg) for offset,arg in enumerate(theorem_args) if arg.endswith(".antt")]
        if (required_values(theorem_args,"--antt")!=proof_names
                or [word for _,word in named_antt]!=proof_names
                or any(not offset or theorem_args[offset-1]!="--antt" for offset,_ in named_antt)):
            raise AssertionError("wrong exact pinned optional theorem proof selection")
        theorem_inputs |= {exact_input(theorem,p,source=True) for p in proof_paths}
        theorem_contracts=optional_contracts(theorem,theorem_args,below,own=crate)
        theorem_inputs |= set(theorem_contracts.values())
        if input_ids(theorem)!=theorem_inputs:
            raise AssertionError("wrong complete optional own theorem declared inputs")

        path,typing_owner,mnemonic=native_theorem_spec(directory,repo,crate)
        typing,identifier,argv,typing_inputs=external_proof(path,typing_owner,mnemonic,crate,"typing")
        if strict_words(argv,external_common|{"--contracts"},set(),crate+" typing")!=[theorem_path]:
            raise AssertionError("wrong exact optional typing own theorem")
        if exact_input(typing,theorem_path)!=theorem_id:
            raise AssertionError("detached optional typing own theorem producer")
        typing_contracts=optional_contracts(typing,argv,below,typing=True)
        typing_inputs |= set(typing_contracts.values())|{theorem_id}
        if input_ids(typing)!=typing_inputs:
            raise AssertionError("wrong complete optional typing declared inputs")
        optional_typing_evidence[crate]={
            "theorem":theorem_path,"theorem_id":theorem_id,
            "typing":path,"typing_id":identifier,
            "theorem_contracts":theorem_contracts,"typing_contracts":typing_contracts,
            "theorem_proof_count":len(proof_paths),"theorem_source_count":len(sources),
        }
        ext_theorems[crate]=(path,identifier)

    common={"--crate-name","--output","--threads","--logic","--logic-hashes","--checked-logic"}
    flag_sets={
        "theorem":common|{"--tests","--interface","--contracts","--antt","--spec","--untracked"},
        "contracts":common|{"--library-crates","--tests","--interface","--contracts","--antt","--untracked"},
        "typing":common|{"--contracts"},
        "verdict":common|{"--bodies","--no-fallback"},
    }
    complete_native={}
    for name,argv in commands.items():
        owner,mnemonic,step,crate,tests=CLAIMS[name]
        action,identifier,output=selected[name]
        words=strict_words(argv,flag_sets[step],{"--tests","--no-fallback"},name)
        if flag_value(argv,"--threads")!="12":
            raise AssertionError("wrong exact selected proof thread option")
        if step=="contracts":
            libraries=flag_value(argv,"--library-crates").split(",")
            if len(libraries)!=len(STD_ORDER) or set(libraries)!=set(STD_ORDER):
                raise AssertionError("wrong exact selected standard library contract list")
        if step in ("contracts","theorem"):
            expected=native_source_role(directory,repo,"atuin_postgres_records.tests" if tests else crate)
            # Pinned _defaults includes the whole existing srcs glob for
            # production and tests. The plain harness includes protocol.rt.
            if words or argv[-2:]!=["--untracked",expected[2]]:
                raise AssertionError("wrong selected crate root or positional input")
            for path,_ in interface_specs(directory,repo,crate,step):
                dep=next(dep for dep in complete_crates if native_prefix(directory,repo,dep)+".rti"==path)
                if command_inputs[name].get(path)!=native_faces[dep]["interface"]["id"]:
                    raise AssertionError("detached exact selected interface producer")
        elif step=="typing":
            if words!=[selected["atuin_postgres_records.theorem"][2]]:
                raise AssertionError("wrong exact shared typing theorem")
        else:
            body_paths=[];body_ids=[];theorem_paths=[];theorem_ids=[]
            for dep in native_crates(crate):
                body=native_faces[dep]["body"]
                body_paths.append(body["path"]);body_ids.append(body["id"])
                if dep in ext_theorems:
                    path,dep_id=ext_theorems[dep]
                else:
                    path,_,_=native_theorem_spec(directory,repo,dep)
                    _,dep_id,exact=selected[Path(path).name]
                    if exact!=path:raise AssertionError("detached exact selected native theorem")
                theorem_paths.append(path);theorem_ids.append(dep_id)
            named_bodies=[(offset,arg) for offset,arg in enumerate(argv) if arg.endswith(".rtb")]
            if (required_values(argv,"--bodies")!=body_paths or [arg for _,arg in named_bodies]!=body_paths
                    or any(not offset or argv[offset-1]!="--bodies" for offset,_ in named_bodies)
                    or words!=theorem_paths):
                raise AssertionError("wrong exact ordered native theorem/body closure")
            for path,dep_id in zip(body_paths+theorem_paths,body_ids+theorem_ids):
                if exact_input(action,path)!=dep_id:
                    raise AssertionError("detached exact native verdict producer input")
                command_inputs[name][path]=dep_id
            complete_native[name]={"theorems":dict(zip(theorem_paths,theorem_ids)),
                "bodies":dict(zip(body_paths,body_ids))}
        output_ids={identifier,unique_output(action,output+".cache")}
        if step=="contracts":
            output_ids |= set(contract_outputs[name].values())
        expected_inputs=set(command_inputs[name].values())|logic_source_ids[name]
        if (input_ids(action)!=expected_inputs or len(action["outputIds"])!=len(output_ids)
                or set(map(int,action["outputIds"]))!=output_ids or output_ids.intersection(expected_inputs)):
            raise AssertionError("wrong complete selected proof input/output inventory")
    # The pinned _publish rule copies only the already selected .verdict,
    # never a symlink, raw object, alternate build, or unproved executable.
    publications = {}
    for crate in (*FIXTURES, "read_test_harness"):
        name = crate+".verdict"
        _, verdict_id, verdict_path = selected[name]
        output = str(directory/crate)
        action, identifier = exact_producer(output,"//:"+crate,"RattlePublish")
        if (input_ids(action)!={verdict_id}
                or [int(value) for value in action["outputIds"]]!=[identifier]
                or expand_args(action)!=["/bin/bash","-c",'cp "$1" "$2"',"",verdict_path,output]):
            raise AssertionError("detached or altered native publication")
        publications[name]={"output":output,"output_id":identifier,
                            "verdict":verdict_path,"verdict_id":verdict_id}
    records = []
    for name, argv in commands.items():
        owner, mnemonic, step, crate, tests = CLAIMS[name]
        record = {"owner": owner, "mnemonic": mnemonic, "step": step, "crate": crate, "tests": tests,
                  "output": selected[name][2], "output_id": selected[name][1],
                  "argument_count": len(argv),
                  "expanded_arguments_sha256": hashlib.sha256(
                      json.dumps(argv, separators=(",", ":")).encode()).hexdigest(),
                  "actual_checked_input_paths_and_ids": command_inputs[name],
                  "named_logic_roots_count": len(required_values(argv, "--logic")),
                  "named_logic_root_direct_source_counts": logic_source_counts[name],
                  "named_logic_root_direct_source_bindings_sha256": logic_source_bindings[name],
                  "named_logic_roots_sha256": hashlib.sha256(json.dumps(
                      required_values(argv, "--logic"), separators=(",", ":")).encode()).hexdigest()}
        if name in ("atuin_postgres_records.tests.theorem", "atuin_postgres_records.tests.linked-theorem"):
            record["consumes_own_test_contracts"] = name == "atuin_postgres_records.tests.linked-theorem"
        if name in contract_outputs:
            record["actual_contract_side_output_paths_and_ids"] = contract_outputs[name]
        if step == "verdict":
            record.update(explicit_no_fallback=True, explicit_axioms=[], declared_axiom_ledger=False,
                          actual_native_publication=publications[name], complete_native_inputs=complete_native[name],
                          optional_typing_provenance=optional_typing_evidence)
        records.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)
    print("Native record test and real backend fixture verdicts: explicit no fallback, no --axiom and no declared axiom ledger", flush=True)
    print(json.dumps({"pinned_compiler_and_logic_makers": makers}, sort_keys=True), flush=True)
    return records, makers


def check_graph(path, report_path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    print("Raw action graph SHA256: " + digest, flush=True)
    records, makers = check_graph_data(json.loads(raw))
    # Retain only validated relative paths, IDs, selected flags, hashes and
    # the exact association. Never upload the raw graph, argv, action env,
    # param files, filesystem paths outside the checked relative roots or
    # arbitrary process environment values.
    head, base = os.environ["RECORD_PROOF_HEAD"], os.environ.get("RECORD_PROOF_BASE", "")
    pin = os.environ["RATTLE_COMMIT"]
    if (not re.fullmatch(r"[0-9a-f]{40}", head)
            or (base and not re.fullmatch(r"[0-9a-f]{40}", base))
            or pin != "3237c1496bb7566637d2bacf51c67d8c984d4e56"):
        raise AssertionError("invalid pinned graph association")
    report = {"head_sha": head, "base_sha": base or None, "rattle_commit": pin,
              "bazel_version": "9.3.1", "fang_postgres_commit": "eb3c017963684453df0273cc1ec884357ebb72ba",
              "fang_postgres_tree": "e1e1fdfbd4839f946da62ddcaec0e1b108489432",
              "raw_graph_sha256": digest, "checked_actions": records, "pinned_compiler_and_logic_makers": makers}
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def graph_fixture():
    # Finite checker controls only. Explicit role/producer model derived
    # from the pinned rules above; actual Bazel graph is required separately.
    directory = Path("bazel-out/k8-fastbuild/bin")
    repo = "rattle+"
    compiler = str(directory / "external" / repo / "rattle")
    logic = directory / "external" / repo / "bazel"
    graph = {"targets": [], "artifacts": [], "pathFragments": [], "depSetOfFiles": [], "actions": []}
    by_path, owner_ids = {}, {}

    def artifact(path):
        if path not in by_path:
            identifier = len(graph["artifacts"]) + 1
            by_path[path] = identifier
            graph["artifacts"].append({"id": identifier, "pathFragmentId": identifier})
            graph["pathFragments"].append({"id": identifier, "label": path})
        return by_path[path]

    def target(owner):
        if owner not in owner_ids:
            identifier = len(owner_ids) + 1
            owner_ids[owner] = identifier
            graph["targets"].append({"id": identifier, "label": owner})
        return owner_ids[owner]

    def action(owner, mnemonic, outputs, inputs=(), args=None, params=False):
        result = {"targetId": target(owner), "mnemonic": mnemonic,
                  "outputIds": [artifact(path) for path in outputs]}
        if inputs:
            # One transitive dep-set and its parent. Include the same ID only
            # once per action input; all selected actions get both dep-sets.
            inputs = list(dict.fromkeys(inputs))
            dep_id = len(graph["depSetOfFiles"]) + 1
            graph["depSetOfFiles"].append({"id": dep_id, "directArtifactIds": [artifact(path) for path in inputs[1:]]})
            graph["depSetOfFiles"].append({"id": dep_id+1, "directArtifactIds": [artifact(inputs[0])],
                                          "transitiveDepSetIds": [dep_id]})
            result["inputDepSetIds"] = [dep_id+1]
        if params:
            nominal = outputs[0] + ".params"
            result.update(arguments=[args[0], "@" + nominal], paramFiles=[{"execPath": nominal, "arguments": args[1:]}])
        elif args is not None:
            result["arguments"] = args
        graph["actions"].append(result)
        return result

    # Actual role matrix; no local primary/side input on either producer,
    # nonlinked theorem or shared typing. Independent fixture uses shared
    # contracts; plain harness uses the test contracts.
    local = {
        "atuin_postgres_records.theorem": ("atuin_postgres_records.contracts", (".below", ".records")),
        "atuin_postgres_records.tests.linked-theorem": ("atuin_postgres_records.tests.contracts", (".below", ".records")),
        "read_test_harness.theorem": ("atuin_postgres_records.tests.contracts", (".below",)),
        **{fixture+".theorem": ("atuin_postgres_records.contracts", (".below",)) for fixture in FIXTURES},
    }
    for name, (owner, mnemonic, step, crate, tests) in CLAIMS.items():
        output = str(directory / name)
        checked = str(logic / ("checked_linux_logic" if step == "verdict" else "checked_logic"))
        hashes = str(logic / ("linux_logic.hashes" if step == "verdict" else "logic.hashes"))
        args = [compiler, step, "--crate-name", crate, "--output", output,
                "--threads","12","--checked-logic", checked, "--logic-hashes", hashes]
        if step=="contracts":
            args += ["--library-crates",",".join(STD_ORDER)]
        inputs = [compiler, checked, hashes]
        for root_name, root_path in logic_root_specs(repo, step == "verdict").items():
            args += ["--logic", root_name+"="+root_path]
            inputs.extend(root_path+"/"+rel for rel in PINNED_LOGIC_SOURCES[root_name])
        if tests:
            args.append("--tests")
        for path, _ in interface_specs(directory, repo, crate, step):
            args += ["--interface", path]
            inputs.append(path)
        for path in external_contract_specs(directory, repo, crate, step):
            args += ["--contracts", path]
            inputs += [path, path+(".layouts" if step == "typing" else ".below")]
        if name in local:
            local_name, sides = local[name]
            path = str(directory / local_name)
            args += ["--contracts", path]
            inputs += [path] + [path+suffix for suffix in sides]
        if step in ("contracts","theorem") and crate == "atuin_postgres_records":
            inputs += list(REPOSITORY_SOURCES+TEST_SOURCES)
            if step == "theorem":
                args += ["--antt", "Lib.antt=proofs/Lib.antt"]
                inputs.append("proofs/Lib.antt")
            args += ["--untracked", "src/lib.rt"]
        elif step == "theorem":
            sources = FIXTURE_SOURCES.get(crate, ("external/" + repo + "/bazel/harness/plain.rt", "external/" + repo + "/bazel/harness/protocol.rt"))
            if crate in PROOF_FIXTURES:
                args += ["--antt", "Lib.antt=proofs/Lib.antt"]
                inputs.append("proofs/Lib.antt")
            args += ["--untracked", sources[0]]
            inputs.extend(sources)
        elif step == "typing":
            path = str(directory / "atuin_postgres_records.theorem")
            inputs.append(path)
            args.append(path)
        elif step == "verdict":
            args.append("--no-fallback")
            bodies=[native_prefix(directory,repo,dep)+".rtb" for dep in native_crates(crate)]
            paths=[native_theorem_spec(directory,repo,dep)[0] for dep in native_crates(crate)]
            args += [word for path in bodies for word in ("--bodies",path)]
            args += paths
            inputs += bodies+paths
        outputs = [output, output+".cache"]
        if step == "contracts":
            outputs += [output+suffix for suffix in (".below", ".records", ".layouts")]
        action(owner, mnemonic, outputs, inputs, args, params=True)

    for crate in (*FIXTURES, "read_test_harness"):
        output=str(directory/crate)
        verdict=str(directory/(crate+".verdict"))
        action("//:"+crate,"RattlePublish",[output],[verdict],["/bin/bash","-c",'cp "$1" "$2"',"",verdict,output])

    for path, owner in external_contract_specs(directory, repo, "atuin_postgres_records", "typing").items():
        words=[word for root,place in logic_root_specs(repo,False).items() for word in ("--logic",root+"="+place)]
        sources=[place+"/"+rel for root,place in logic_root_specs(repo,False).items() for rel in PINNED_LOGIC_SOURCES[root]]
        checked=str(logic/"checked_logic");hash_path=str(logic/"logic.hashes")
        action(owner,"RattleContracts",[path+suffix for suffix in ("",".below",".records",".layouts",".cache")],
               [compiler,checked,hash_path]+sources,[compiler,"contracts","--crate-name",Path(path).stem,
               "--output",path,"--threads","12","--checked-logic",checked,"--logic-hashes",hash_path]+words,params=True)
    complete_crates=tuple(dict.fromkeys(crate for program in (*FIXTURES,"read_test_harness")
                                        for crate in native_crates(program)))
    for crate in complete_crates:
        prefix=native_prefix(directory,repo,crate)
        name,tests,root,sources,deps,standard=native_source_role(directory,repo,crate)
        for step,ext,sideflag,sideext,mnemonic in (("interface",".rti","--codegen-output",".rtc","RattleInterface"),
                ("bodies",".rtb","--export-output",".rtg","RattleBodies")):
            path=prefix+ext;side=prefix+sideext
            args=[compiler,step,"--crate-name",name,"--threads","1","--output",path,sideflag,side]
            if tests:args.append("--tests")
            if standard:args += ["--library-crates",name]
            inputs=[compiler]+list(sources)
            for flag,extension in (("--interface",".rti"),("--codegen-interface",".rtc")):
                for dep in deps:
                    dependency=native_prefix(directory,repo,dep)+extension
                    inputs.append(dependency);args += [flag,dependency]
            args.append(root)
            action(native_owner(repo,crate),mnemonic,[path,side],inputs,args,params=True)

    def logical_inventory(linux):
        selected=logic_root_specs(repo,linux)
        words=[word for root,place in selected.items() for word in ("--logic",root+"="+place)]
        paths=[place+"/"+rel for root,place in selected.items() for rel in PINNED_LOGIC_SOURCES[root]]
        return words,paths
    for crate in STD_ORDER:
        path,owner,mnemonic=native_theorem_spec(directory,repo,crate)
        words,paths=logical_inventory(False)
        checked=str(logic/"checked_logic");hash_path=str(logic/"logic.hashes")
        selection=["--sliced"]+[word for name in STD_UNPROVED.get(crate,()) for word in ("--unproved-module",name)]
        action(owner,mnemonic,[path,path+".cache"],[compiler,checked,hash_path]+paths,
               [compiler,"theorem","--crate-name",crate,"--output",path,"--threads","12",
                "--checked-logic",checked,"--logic-hashes",hash_path]+words+selection,params=True)

    for crate in PACKAGE_ORDER:
        owner=native_owner(repo,crate)
        prefix=native_prefix(directory,repo,crate)
        name,tests,root,sources,deps,standard=native_source_role(directory,repo,crate)
        words,paths=logical_inventory(False)
        checked=str(logic/"checked_logic");hash_path=str(logic/"logic.hashes")
        common=["--crate-name",crate,"--threads","12","--checked-logic",checked,"--logic-hashes",hash_path]+words
        common_inputs=[compiler,checked,hash_path]+paths
        theorem_path=prefix+".theorem"
        theorem_args=[compiler,"theorem","--output",theorem_path]+common
        theorem_inputs=common_inputs+list(sources)
        for flag,extension in (("--interface",".rti"),("--codegen-interface",".rtc")):
            selected=deps if flag=="--interface" or crate=="fang_postgres" else ()
            for dep in selected:
                path=native_prefix(directory,repo,dep)+extension
                theorem_args += [flag,path];theorem_inputs.append(path)
        below=(*STD_ORDER,"fang","fang_uuid") if crate=="atuin_record_codec" else STD_ORDER
        for dep in (*below,crate):
            path=native_prefix(directory,repo,dep)+".contracts"
            theorem_args += ["--contracts",path]
            theorem_inputs += [path,path+".below"]
            if dep==crate:theorem_inputs.append(path+".records")
        for rel in OPTIONAL_PROOFS[crate]:
            path="external/"+crate+"+/"+rel
            theorem_args += ["--antt",rel.removeprefix("proofs/")+"="+path]
            theorem_inputs.append(path)
        theorem_args += ["--untracked",root]
        action(owner,"RattleTheorem",[theorem_path,theorem_path+".cache"],theorem_inputs,theorem_args,params=True)
        typing_path=prefix+".typing"
        typing_args=[compiler,"typing","--output",typing_path]+common
        typing_inputs=list(common_inputs)
        for dep in below:
            path=native_prefix(directory,repo,dep)+".contracts"
            typing_args += ["--contracts",path];typing_inputs += [path,path+".layouts"]
        typing_args.append(theorem_path);typing_inputs.append(theorem_path)
        action(owner,"RattleTyping",[typing_path,typing_path+".cache"],typing_inputs,typing_args,params=True)

    action("@@"+repo+"//:bootstrapped","Genrule",[compiler],["external/"+repo+"/build/rattle"])
    roots=logic_root_specs(repo,True)
    names=tuple(roots)
    script="external/"+repo+"/bazel/hash_library.sh"
    predecessor=None
    for label,added in (("compiler_logic",names[:16]),("stated_logic",names[16:37]),
                        ("logic",names[37:41]),("linux_logic",names[41:])):
        output=str(logic/(label+".hashes"))
        commands_for_stage=["cat "+predecessor] if predecessor is not None else []
        inputs=[script]+([predecessor] if predecessor is not None else [])
        for root in added:
            place=roots[root];rel=PINNED_LOGIC_SOURCES[root]
            commands_for_stage.append("bash "+script+" "+root+" '"+place+"' "+" ".join(rel))
            inputs.extend(place+"/"+name for name in rel)
        shell="set -e\nexec > "+output+"\n"+"\n".join(commands_for_stage)
        action("@@"+repo+"//bazel:"+label,"Action",[output],inputs,["/bin/bash","-c",shell])
        predecessor=output
    for linux in (False,True):
        label="checked_linux_logic" if linux else "checked_logic"
        output=str(logic/label)
        hash_path=str(logic/("linux_logic.hashes" if linux else "logic.hashes"))
        base=str(logic/"checked_logic")
        words,paths=logical_inventory(linux)
        shell="set -e\n"+(("cp -RL "+base+"/. "+output+"\nchmod -R u+w "+output+"\n") if linux else "")+'exec '+compiler+' "$@"'
        action("@@"+repo+"//bazel:"+label,"RattleLogic",[output],[compiler,hash_path]+paths+([base] if linux else []),
            ["/bin/bash","-c",shell,"","logic","--crate-name",label,"--output",output,"--threads","12",
             "--logic-hashes",hash_path]+words)
    return graph, by_path


FIXTURE_SHARDS = 4  # Hosted ubuntu-24.04; no partial-shard CLI.


class AcceptedMutation(AssertionError):
    """The verifier accepted a graph the control expected it to reject."""


def require_rejected_graph(graph, change, ordinal):
    import copy
    bad=copy.deepcopy(graph)
    change(bad)
    try:
        check_graph_data(bad)
    except AssertionError:
        return
    raise AcceptedMutation(f"malformed proof graph accepted at control {ordinal}")


def check_graph_fixture_shard(shard):
    import copy
    graph, paths = graph_fixture()
    records, makers = check_graph_data(graph)
    if len(records) != len(CLAIMS) or len(makers) != 7:
        raise AssertionError("missing finite action/maker witness")
    directory = Path("bazel-out/k8-fastbuild/bin")
    repo = "rattle+"
    compiler = str(directory / "external" / repo / "rattle")
    logic = directory / "external" / repo / "bazel"
    local_names = ("atuin_postgres_records.contracts","atuin_postgres_records.tests.contracts")
    expected_local = {
        "atuin_postgres_records.theorem": {local_names[0],local_names[0]+".below",local_names[0]+".records"},
        "atuin_postgres_records.tests.linked-theorem": {local_names[1],local_names[1]+".below",local_names[1]+".records"},
        "read_test_harness.theorem": {local_names[1],local_names[1]+".below"},
        **{fixture+".theorem": {local_names[0],local_names[0]+".below"} for fixture in FIXTURES},
    }
    for record in records:
        name = Path(record["output"]).name
        actual = {Path(path).name for path in record["actual_checked_input_paths_and_ids"]
                  if any(Path(path).name == local or Path(path).name.startswith(local+".") for local in local_names)}
        if actual != expected_local.get(name,set()):
            raise AssertionError("wrong finite local contract role")
        outputs = {Path(path).name for path in record.get("actual_contract_side_output_paths_and_ids",{})}
        if outputs != ({name+side for side in (".below",".records",".layouts")} if name in local_names else set()):
            raise AssertionError("wrong finite contract producer role")
        count=42 if record["step"]=="verdict" else 41
        direct=record["named_logic_root_direct_source_counts"]
        expected={root:len(PINNED_LOGIC_SOURCES[root]) for root in logic_root_specs(repo,record["step"]=="verdict")}
        if record["named_logic_roots_count"]!=count or direct!=expected or sum(direct.values())!=(1759 if record["step"]=="verdict" else 1749):
            raise AssertionError("wrong finite complete named logic source role")

    private_fixture=copy.deepcopy(graph)
    marker="synthetic-unselected-private-marker"
    private_fixture["actions"][0]["environmentVariables"]=[{"key":"PRIVATE","value":marker}]
    # The BUILD specifies no --env; arbitrary action environment is scrubbed.
    serialized=json.dumps(check_graph_data(private_fixture))
    if marker in serialized or "environmentVariables" in serialized or "paramFiles" in serialized:
        raise AssertionError("nonselected content escaped scrubbed graph record")

    scheduled=controls=0
    def refused(change):
        nonlocal scheduled,controls
        ordinal=scheduled
        scheduled+=1
        if ordinal % FIXTURE_SHARDS != shard:
            return
        require_rejected_graph(graph, change, ordinal)
        controls+=1
        if controls % 128 == 0:
            print(f"Synthetic graph shard {shard}: {controls} rejected", flush=True)

    def params(bad,index):
        return bad["actions"][index]["paramFiles"][0]["arguments"]

    def before_root(bad,index,words):
        args=params(bad,index)
        pos=args.index("--untracked") if "--untracked" in args else len(args)
        args[pos:pos]=words

    def dep_group(bad,index):
        return bad["depSetOfFiles"][index*2]

    def remove_input(bad,index,path):
        identifier=paths[path]
        for group in bad["depSetOfFiles"][index*2:index*2+2]:
            if identifier in group["directArtifactIds"]:
                group["directArtifactIds"].remove(identifier)
                return
        raise ValueError("fixture input missing")

    def append_input(bad,index,path):
        if path in paths:
            identifier=paths[path]
        else:
            identifier=len(bad["artifacts"])+1
            fragment=len(bad["pathFragments"])+1
            bad["pathFragments"].append({"id":fragment,"label":path})
            bad["artifacts"].append({"id":identifier,"pathFragmentId":fragment})
        dep_group(bad,index)["directArtifactIds"].append(identifier)

    def ambiguous(bad,path):
        identifier=paths[path]
        original=next(item for item in bad["artifacts"] if item["id"]==identifier)
        bad["artifacts"].append({"id":len(bad["artifacts"])+1,"pathFragmentId":original["pathFragmentId"]})

    def producer(bad,path):
        return next(item for item in bad["actions"] if paths[path] in item["outputIds"])

    def change_selector(bad,index,path,selector):
        args=params(bad,index)
        args[args.index(path)-1]=selector

    def omit_contract(bad,index,path,side):
        args=params(bad,index)
        at=args.index(path)
        del args[at-1:at+1]
        remove_input(bad,index,path)
        remove_input(bad,index,path+side)

    def move_side(bad,path,other):
        producer(bad,path)["outputIds"].remove(paths[path])
        producer(bad,other)["outputIds"].append(paths[path])

    names=list(CLAIMS)
    indices={name:index for index,name in enumerate(names)}
    for index,(name,(_,_,step,crate,tests)) in enumerate(CLAIMS.items()):
        for flag in ("--unproved","--unproved-module","--if-io-tests","--sliced","--axiom","--fallback","--codegen-interface","--only","--trial","--records","--mir","--no-callees","--env"):
            refused(lambda bad,i=index,f=flag: before_root(bad,i,[f]))
            refused(lambda bad,i=index,f=flag: before_root(bad,i,[f+"=bad"]))
        checked=str(logic / ("checked_linux_logic" if step=="verdict" else "checked_logic"))
        hashes=str(logic / ("linux_logic.hashes" if step=="verdict" else "logic.hashes"))
        for path in (compiler,checked,hashes):
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,p=path: ambiguous(bad,p))
        for flag in ("--crate-name","--output","--checked-logic","--logic-hashes"):
            refused(lambda bad,i=index,f=flag: params(bad,i).__setitem__(params(bad,i).index(f)+1,"detached"))
        refused(lambda bad,i=index: bad["actions"][i]["outputIds"].pop())
        if tests:
            refused(lambda bad,i=index: params(bad,i).remove("--tests"))
        else:
            refused(lambda bad,i=index: before_root(bad,i,["--tests"]))
        if step=="verdict":
            refused(lambda bad,i=index: params(bad,i).remove("--no-fallback"))
            refused(lambda bad,i=index: params(bad,i).append("--no-fallback"))
            refused(lambda bad,i=index: params(bad,i).append("--no-fallback=bad"))
        else:
            refused(lambda bad,i=index: before_root(bad,i,["--no-fallback"]))
        for path in ("external/rattle+/antt/lib/src/Lib.antt","external/rattle++call_table+call_table/src/Lib.antt"):
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,p=path: ambiguous(bad,p))
            refused(lambda bad,p=path: bad["actions"][0]["outputIds"].append(paths[p]))
        call_table="RattleCallTable=external/rattle++call_table+call_table/src"
        for replacement in ("RattleCallTable=external/rattle+/logic/linux/table/src","RattleCallTable=external/rattle++fake+call_table/src"):
            refused(lambda bad,i=index,r=replacement: params(bad,i).__setitem__(params(bad,i).index(call_table),r))
        refused(lambda bad,i=index: before_root(bad,i,["--logic","Unknown=external/other/root"]))
        def reorder_roots(bad,i=index):
            args=params(bad,i)
            a=args.index("--logic")+1
            b=args.index("--logic",a+1)+1
            args[a],args[b]=args[b],args[a]
        refused(reorder_roots)
        if step in ("contracts","theorem"):
            refused(lambda bad,i=index: params(bad,i).append("unexpected-after-root"))
            refused(lambda bad,i=index: before_root(bad,i,["--untracked","detached.rt"]))
        refused(lambda bad,i=index: before_root(bad,i,["--spec","detached=untracked"]))
        expected_interfaces=interface_specs(directory,repo,crate,step)
        for path,owner in expected_interfaces:
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,i=index,p=path: before_root(bad,i,["--interface",p]))
            refused(lambda bad,i=index,p=path: change_selector(bad,i,p,"--spec"))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
        if expected_interfaces:
            def reorder_interfaces(bad,i=index,first=expected_interfaces[0][0],last=expected_interfaces[-1][0]):
                a=params(bad,i)
                x,y=a.index(first),a.index(last)
                a[x],a[y]=a[y],a[x]
            refused(reorder_interfaces)
        refused(lambda bad,i=index: append_input(bad,i,str(directory/"other.rti")))
        refused(lambda bad,i=index: before_root(bad,i,["--interface",str(directory/"other.rti")]))
        for side in (".cache",".other"):
            extra=str(directory/"external/rattle+/library/core/core.contracts")+side
            refused(lambda bad,i=index,p=extra: append_input(bad,i,p))
            refused(lambda bad,i=index,p=extra: before_root(bad,i,[p]))
        if crate=="atuin_postgres_records" and step in ("theorem","contracts"):
            for path in REPOSITORY_SOURCES+TEST_SOURCES:
                refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            if step=="theorem":
                refused(lambda bad,i=index: remove_input(bad,i,"proofs/Lib.antt"))
        elif crate in FIXTURE_SOURCES and step=="theorem":
            for path in FIXTURE_SOURCES[crate]:
                refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,i=index: append_input(bad,i,"tests/unselected.rt"))
        # Exact one actual local proof binding for library and fixture
        # theorems; no hidden or invented selector/input on any other role.
        expected_antt=step=="theorem" and crate in ("atuin_postgres_records", *PROOF_FIXTURES)
        proof="proofs/Lib.antt"
        named="Lib.antt="+proof
        refused(lambda bad,i=index: before_root(bad,i,["--antt","Detached=untracked"]))
        refused(lambda bad,i=index: before_root(bad,i,["--antt="+named]))
        refused(lambda bad,i=index: before_root(bad,i,[proof]))
        refused(lambda bad,i=index: before_root(bad,i,[named]))
        refused(lambda bad,i=index: before_root(bad,i,["--spec",named]))
        refused(lambda bad,i=index: before_root(bad,i,["--antt","WrongAlias="+proof]))
        refused(lambda bad,i=index: append_input(bad,i,"proofs/Unexpected.antt"))
        refused(lambda bad,i=index: before_root(bad,i,["--antt","Unexpected=proofs/Unexpected.antt"]))
        if expected_antt:
            refused(lambda bad,i=index: remove_input(bad,i,proof))
            refused(lambda bad,i=index: params(bad,i).__setitem__(params(bad,i).index(named),"Lib.antt=detached/Lib.antt"))
            refused(lambda bad,i=index: before_root(bad,i,["--antt",named]))
            def omit_proof_selector(bad,i=index):
                args=params(bad,i)
                pos=args.index(named)
                del args[pos-1:pos+1]
            refused(omit_proof_selector)
            refused(lambda bad: ambiguous(bad,proof))
            refused(lambda bad: bad["actions"][0]["outputIds"].append(paths[proof]))
        else:
            refused(lambda bad,i=index: append_input(bad,i,proof))
            refused(lambda bad,i=index: before_root(bad,i,["--antt",named]))
        # Every producer's own exact output may occur only once as --output.
        if step=="contracts":
            primary=str(directory/name)
            for path in (primary,primary+".below",primary+".records",primary+".layouts"):
                refused(lambda bad,i=index,p=path: append_input(bad,i,p))
                refused(lambda bad,i=index,p=path: bad["actions"][i]["outputIds"].remove(paths[p]))
                refused(lambda bad,i=index,p=path: bad["actions"][i]["outputIds"].append(paths[p]))
            for option in ([],["--contracts"],["--output"],["--spec"]):
                refused(lambda bad,i=index,p=primary,o=option: before_root(bad,i,o+[p]))
        for path,owner in external_contract_specs(directory,repo,crate,step).items():
            side=".layouts" if step=="typing" else ".below"
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,i=index,p=path,s=side: remove_input(bad,i,p+s))
            refused(lambda bad,i=index,p=path,s=side: omit_contract(bad,i,p,s))
            refused(lambda bad,i=index,p=path: before_root(bad,i,[p]))
            refused(lambda bad,i=index,p=path: before_root(bad,i,["--contracts",p]))
            refused(lambda bad,i=index,p=path: before_root(bad,i,["--contracts="+p]))
            refused(lambda bad,i=index,p=path: change_selector(bad,i,p,"--interface"))
            refused(lambda bad,i=index,p=path: append_input(bad,i,p+".records"))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("targetId",graph["actions"][0]["targetId"]))
            refused(lambda bad,p=path,s=side: move_side(bad,p+s,compiler))
        if name in expected_local:
            for local_name in sorted(expected_local[name]):
                path=str(directory/local_name)
                refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            primary=str(directory/next(value for value in expected_local[name] if value in local_names))
            refused(lambda bad,i=index,p=primary: before_root(bad,i,["--contracts",p]))
        elif step!="contracts":
            for local_name in local_names:
                for side in ("",".below",".records",".layouts"):
                    refused(lambda bad,i=index,p=str(directory/local_name)+side: append_input(bad,i,p))
    # Full-source omissions and extra artifacts are rejected even if the
    # caller preserves every named root and all old witness Lib.antt files.
    for index,(name,(_,_,step,crate,tests)) in enumerate(CLAIMS.items()):
        roots=logic_root_specs(repo,step=="verdict")
        for root in ("std","RattleCallTable"):
            rel=next(rel for rel in PINNED_LOGIC_SOURCES[root] if rel!="Lib.antt")
            path=roots[root]+"/"+rel
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
        refused(lambda bad,i=index: append_input(bad,i,"external/rattle+/antt/lib/src/Unselected.antt"))
        refused(lambda bad,i=index: append_input(bad,i,"tests/unselected_input.bin"))
        refused(lambda bad,i=index: bad["actions"][i]["outputIds"].append(paths[compiler]))
        refused(lambda bad,i=index: params(bad,i).__setitem__(params(bad,i).index("--threads")+1,"1"))
        refused(lambda bad,i=index: before_root(bad,i,["--threads","12"]))
        if step=="verdict":
            # Remove exact selector and declared artifact together. The
            # old two-local-theorem-only gate accepted these coherent gaps.
            def omit_body(bad,i=index,p=native_prefix(directory,repo,"fang_postgres")+".rtb"):
                args=params(bad,i);at=args.index(p);del args[at-1:at+1];remove_input(bad,i,p)
            def omit_theorem(bad,i=index,p=native_theorem_spec(directory,repo,"atuin_record_codec")[0]):
                params(bad,i).remove(p);remove_input(bad,i,p)
            refused(omit_body);refused(omit_theorem)
            refused(lambda bad,i=index,p=native_prefix(directory,repo,"fang_uuid")+".rtb": before_root(bad,i,["--bodies",p]))
            refused(lambda bad,i=index,p=native_theorem_spec(directory,repo,"fang_uuid")[0]: before_root(bad,i,[p]))
            def substitute_body(bad,i=index):
                old=native_prefix(directory,repo,"fang_postgres")+".rtb"
                new=native_prefix(directory,repo,"fang_uuid")+".rtb"
                args=params(bad,i);args[args.index(old)]=new;remove_input(bad,i,old)
            refused(substitute_body)

            def substitute_theorem(bad,i=index):
                old=native_theorem_spec(directory,repo,"fang_postgres")[0]
                new=native_theorem_spec(directory,repo,"fang_uuid")[0]
                args=params(bad,i);args[args.index(old)]=new;remove_input(bad,i,old)
            def reorder_native_bodies(bad,i=index):
                args=params(bad,i)
                first=args.index(native_prefix(directory,repo,"fang_postgres")+".rtb")
                second=args.index(native_prefix(directory,repo,"fang_uuid")+".rtb")
                args[first],args[second]=args[second],args[first]
            refused(substitute_theorem);refused(reorder_native_bodies)

    # Detached main/test/theorem and verdict links are rejected independently.
    for consumer,dependency in (("atuin_postgres_records.typing","atuin_postgres_records.theorem"),
        ("read_test_harness.verdict","atuin_postgres_records.tests.linked-theorem"),
        ("read_test_harness.verdict","read_test_harness.theorem"),
        *((fixture+".verdict", dependency) for fixture in FIXTURES
          for dependency in ("atuin_postgres_records.typing", fixture+".theorem"))):
        index=indices[consumer]
        path=str(directory/dependency)
        refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
        refused(lambda bad,i=index,p=path: params(bad,i).remove(p))

    # Each real fixture must have its own selected native publication. Six
    # corruptions per producer preserve the other valid roles.
    for crate in (*FIXTURES, "read_test_harness"):
        output=str(directory/crate)
        verdict=str(directory/(crate+".verdict"))
        index=next(i for i,action in enumerate(graph["actions"]) if paths[output] in action["outputIds"])
        refused(lambda bad,p=output: producer(bad,p).__setitem__("mnemonic","FileWrite"))
        refused(lambda bad,p=output: producer(bad,p).__setitem__("targetId",graph["actions"][0]["targetId"]))
        refused(lambda bad,i=index,p=verdict: remove_input(bad,i,p))
        refused(lambda bad,i=index,p=verdict+".cache": append_input(bad,i,p))
        refused(lambda bad,p=output: producer(bad,p)["arguments"].__setitem__(2,"true"))
        refused(lambda bad,p=output: producer(bad,p)["arguments"].__setitem__(4,p))
    # Actual pinned compiler/hash/checked logic producer identities, including
    # their declared source and parent inputs, not merely consumer path words.
    for witness in makers:
        path=witness["path"]
        refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
        refused(lambda bad,p=path: producer(bad,p).__setitem__("targetId",graph["actions"][0]["targetId"]))
        refused(lambda bad,p=path: producer(bad,p)["outputIds"].append(paths[p]))
        refused(lambda bad,p=path: ambiguous(bad,p))
        for dependency in sorted(witness["declared_inputs"]):
            def remove_maker_input(bad,p=path,d=dependency):
                action=producer(bad,p)
                for dep in bad["depSetOfFiles"]:
                    identifier=paths[d]
                    # Two-level parent + child used by the finite fixture.
                    own=action["inputDepSetIds"][0]
                    if dep["id"] in (own,own-1) and identifier in dep["directArtifactIds"]:
                        dep["directArtifactIds"].remove(identifier)
                        return
                raise ValueError("fixture maker input missing")
            refused(remove_maker_input)
    def drop_producer_input(bad,p,dependency):
        action=producer(bad,p)
        identifier=paths[dependency]
        own=action["inputDepSetIds"][0]
        for group in bad["depSetOfFiles"]:
            if group["id"] in (own,own-1) and identifier in group["directArtifactIds"]:
                group["directArtifactIds"].remove(identifier);return
        raise ValueError("fixture producer input missing")
    roots=logic_root_specs(repo,True)
    names=tuple(roots)
    for label,stage in (("compiler_logic",names[:16]),("stated_logic",names[16:37]),
                        ("logic",names[37:41]),("linux_logic",names[41:])):
        path=str(logic/(label+".hashes"))
        root=stage[0];rel=PINNED_LOGIC_SOURCES[root]
        source=roots[root]+"/"+rel[0]
        def omit_hash_source(bad,p=path,d=source,relpath=rel[0]):
            action=producer(bad,p)
            # Correlated omission: remove the command word and the source.
            lines=action["arguments"][2].split("\n")
            index=next(i for i,line in enumerate(lines) if line.startswith("bash ") and (" '"+d.removesuffix("/"+relpath)+"' ") in line)
            words=lines[index].split(" ");words.remove(relpath);lines[index]=" ".join(words)
            action["arguments"][2]="\n".join(lines)
            drop_producer_input(bad,p,d)
        refused(omit_hash_source)
        def reorder_hash_source(bad,p=path,r=stage[0]):
            action=producer(bad,p);lines=action["arguments"][2].split("\n")
            place=roots[r];index=next(i for i,line in enumerate(lines) if line.startswith("bash ") and (" '"+place+"' ") in line)
            words=lines[index].split(" ")
            if len(PINNED_LOGIC_SOURCES[r])<2:
                # The actual selected first root in each stage has >=2.
                raise AssertionError("invalid reorder fixture root")
            words[-1],words[-2]=words[-2],words[-1]
            lines[index]=" ".join(words);action["arguments"][2]="\n".join(lines)
        refused(reorder_hash_source)
        refused(lambda bad,p=path,d=source: drop_producer_input(bad,p,d))
        refused(lambda bad,p=path: producer(bad,p)["arguments"].__setitem__(2,"set -e\ntrue"))
    for linux,label in ((False,"checked_logic"),(True,"checked_linux_logic")):
        path=str(logic/label)
        rel=PINNED_LOGIC_SOURCES["std"][0];source=roots["std"]+"/"+rel
        refused(lambda bad,p=path,d=source: drop_producer_input(bad,p,d))
        refused(lambda bad,p=path: producer(bad,p)["arguments"].__setitem__(2,"set -e\nexit 0"))
        refused(lambda bad,p=path: producer(bad,p)["arguments"].__setitem__(3,"unexpected"))
        refused(lambda bad,p=path: producer(bad,p)["arguments"].__setitem__(producer(bad,p)["arguments"].index("--threads")+1,"1"))
    for dep in ("fang_postgres","fang","fang_uuid","atuin_record_codec","read_fixture","write_fixture","reset_fixture","prepared_consumer"):
        prefix=native_prefix(directory,repo,dep)
        root=native_source_role(directory,repo,dep)[2]
        for ext in (".rti",".rtb"):
            path=prefix+ext
            refused(lambda bad,p=path,d=root: drop_producer_input(bad,p,d))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
    for dep in PACKAGE_ORDER:
        path=native_theorem_spec(directory,repo,dep)[0]
        source=roots["std"]+"/"+PINNED_LOGIC_SOURCES["std"][0]
        refused(lambda bad,p=path,d=source: drop_producer_input(bad,p,d))
        refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
    # External dependency proof-selection exceptions are pinned by role.
    # An unproved or sliced optional dependency cannot borrow the checked
    # native verdict's trust just because its output path still matches.
    def producer_params(bad,path):
        return producer(bad,path)["paramFiles"][0]["arguments"]
    for dep in STD_ORDER:
        contract=native_prefix(directory,repo,dep)+".contracts"
        theorem=native_theorem_spec(directory,repo,dep)[0]
        for flag in ("--unproved","--sliced","--unproved-module"):
            value=[flag,"unexpected"] if flag=="--unproved-module" else [flag]
            refused(lambda bad,p=contract,v=value: producer_params(bad,p).extend(v))
        refused(lambda bad,p=theorem: producer_params(bad,p).append("--unproved"))
        refused(lambda bad,p=theorem: producer_params(bad,p).remove("--sliced"))
        refused(lambda bad,p=theorem: producer_params(bad,p).append("--sliced"))
        refused(lambda bad,p=theorem: producer_params(bad,p).extend(["--unproved-module","unexpected"]))
        # Production dependency makers must not silently alter crate
        # features, environment, assertions, processor, edition or tests.
        for path in (contract,theorem):
            for flag in ("--tests","--feature","--env","--no-debug-assertions","--processor","--edition"):
                words=[flag] if flag=="--tests" else [flag,"unexpected"]
                refused(lambda bad,p=path,v=words: producer_params(bad,p).extend(v))
                refused(lambda bad,p=path,f=flag: producer_params(bad,p).append(f+"=unexpected"))
        if STD_UNPROVED.get(dep):
            def omit_std_unproved(bad,p=theorem,module=STD_UNPROVED[dep][0]):
                args=producer_params(bad,p);at=args.index(module);del args[at-1:at+1]
            refused(omit_std_unproved)
    for dep in PACKAGE_ORDER:
        prefix=native_prefix(directory,repo,dep)
        theorem=prefix+".theorem";typing=prefix+".typing";contract=prefix+".contracts"
        for path in (theorem,typing,contract):
            for flag in ("--unproved","--sliced","--unproved-module"):
                value=[flag,"unexpected"] if flag=="--unproved-module" else [flag]
                refused(lambda bad,p=path,v=value: producer_params(bad,p).extend(v))
                refused(lambda bad,p=path,f=flag: producer_params(bad,p).append(f+"=unexpected"))
        for path in (contract,theorem,typing):
            for flag in ("--tests","--feature","--env","--no-debug-assertions","--processor","--edition"):
                words=[flag] if flag=="--tests" else [flag,"unexpected"]
                refused(lambda bad,p=path,v=words: producer_params(bad,p).extend(v))
                refused(lambda bad,p=path,f=flag: producer_params(bad,p).append(f+"=unexpected"))
        # Correlate omission/substitution of positional own theorem and
        # declared IDs, and primary contract plus selected sides.
        def omit_typing_theorem(bad,p=typing,d=theorem):
            producer_params(bad,p).remove(d);drop_producer_input(bad,p,d)
        refused(omit_typing_theorem)
        def wrong_typing_theorem(bad,p=typing,d=theorem,
                                substitute=native_prefix(directory,repo,"fang_uuid" if dep!="fang_uuid" else "fang")+".theorem"):
            args=producer_params(bad,p);args[args.index(d)]=substitute
            drop_producer_input(bad,p,d)
            action=producer(bad,p);own=action["inputDepSetIds"][0]
            group=next(group for group in bad["depSetOfFiles"] if group["id"]==own)
            group["directArtifactIds"].append(paths[substitute])
        refused(wrong_typing_theorem)
        def omit_optional_contract(bad,p,contract_path,sides):
            args=producer_params(bad,p);at=args.index(contract_path);del args[at-1:at+1]
            drop_producer_input(bad,p,contract_path)
            for suffix in sides:drop_producer_input(bad,p,contract_path+suffix)
        refused(lambda bad,p=typing,d=native_prefix(directory,repo,"std")+".contracts":
                omit_optional_contract(bad,p,d,(".layouts",)))
        refused(lambda bad,p=theorem,d=contract:
                omit_optional_contract(bad,p,d,(".below",".records")))
        refused(lambda bad,p=theorem,d=contract: drop_producer_input(bad,p,d+".records"))
        refused(lambda bad,p=typing,d=native_prefix(directory,repo,"std")+".contracts.layouts":
                drop_producer_input(bad,p,d))
        refused(lambda bad,p=theorem: producer(bad,p).__setitem__("mnemonic","FileWrite"))
    for path in ("external/rattle+/build/rattle","external/rattle+/bazel/hash_library.sh"):
        refused(lambda bad,p=path: bad["actions"][0]["outputIds"].append(paths[p]))
        refused(lambda bad,p=path: ambiguous(bad,p))
    for name in ("checked_logic","checked_linux_logic"):
        path=str(logic/name)
        refused(lambda bad,p=path: producer(bad,p)["arguments"].append("--axiom"))
        refused(lambda bad,p=path: producer(bad,p)["arguments"].append("--unproved=bad"))
    refused(lambda bad: bad["actions"].append(copy.deepcopy(bad["actions"][0])))
    refused(lambda bad: bad["actions"][0]["paramFiles"].append(copy.deepcopy(bad["actions"][0]["paramFiles"][0])))
    if controls != len(range(shard, scheduled, FIXTURE_SHARDS)) or controls == 0:
        raise AssertionError("incomplete synthetic graph shard")
    print(f"Synthetic graph shard {shard}: {controls} of {scheduled} controls", flush=True)
    return shard,scheduled,controls


def exact_fixture_receipts(receipts):
    if (len(receipts)!=FIXTURE_SHARDS
            or any(type(receipt) is not tuple or len(receipt)!=3
                   or any(type(value) is not int for value in receipt) for receipt in receipts)
            or [receipt[0] for receipt in receipts]!=list(range(FIXTURE_SHARDS))):
        raise AssertionError("missing, competing or malformed synthetic graph shard identity")
    total=receipts[0][1]
    if (total<FIXTURE_SHARDS
            or any(n!=total or passed!=len(range(shard,total,FIXTURE_SHARDS))
                   for shard,n,passed in receipts)
            or sum(passed for _,_,passed in receipts)!=total):
        raise AssertionError("incomplete synthetic graph control coverage")
    return total


def collect_fixture_shards(worker):
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    # Fork on the hosted Linux runner so all workers share the same interpreter hash seed.
    # Each worker enumerates the original controls in order and runs one residue class.
    with ProcessPoolExecutor(max_workers=FIXTURE_SHARDS, mp_context=get_context("fork")) as executor:
        receipts=list(executor.map(worker, range(FIXTURE_SHARDS)))
    return exact_fixture_receipts(receipts)


def failing_fixture_worker(shard):
    if shard == 1:
        raise RuntimeError("synthetic-worker-sentinel")
    return shard,FIXTURE_SHARDS,1


def check_fixture_runner_controls():
    # Exercise the actual parent collector and exact receipt validator, not a
    # competing model of them. These finite controls run before the real suite.
    try:
        collect_fixture_shards(failing_fixture_worker)
    except RuntimeError as error:
        if str(error)!="synthetic-worker-sentinel":
            raise
    else:
        raise AssertionError("synthetic graph worker exception was ignored")

    total=2*FIXTURE_SHARDS+1
    good=[(shard,total,len(range(shard,total,FIXTURE_SHARDS)))
          for shard in range(FIXTURE_SHARDS)]
    if exact_fixture_receipts(good)!=total:
        raise AssertionError("valid complete synthetic graph receipts rejected")
    bad_receipts=(
        good[:-1],                            # missing receipt
        good+[good[-1]],                      # extra receipt
        [good[0],good[0],*good[2:]],           # repeated identity
        [good[1],good[0],*good[2:]],           # wrong ordered identity
        [(FIXTURE_SHARDS,total,good[0][2]),*good[1:]],  # foreign identity
        [(0,total+1,good[0][2]),*good[1:]],     # different scheduled total
        [(0,total,good[0][2]-1),*good[1:]],     # missing rejection
        [(0,total,good[0][2]-1),(1,total,good[1][2]+1),*good[2:]], # sum alone is insufficient
        [(True,total,good[0][2]),*good[1:]],    # bool is not an integer identity
    )
    for receipts in bad_receipts:
        try:
            exact_fixture_receipts(receipts)
        except AssertionError:
            continue
        raise AssertionError("invalid synthetic graph receipts accepted")

    # A legitimate no-op on a fresh known-good full graph must be accepted by
    # the verifier and, therefore, be a hard failure of the negative runner.
    graph,_=graph_fixture()
    try:
        require_rejected_graph(graph,lambda bad: None,0)
    except AcceptedMutation:
        pass
    else:
        raise AssertionError("accepted no-op mutation was silently counted as rejected")
    print(f"Synthetic graph runner controls: worker exception, {len(bad_receipts)} invalid receipts, accepted no-op hard failure", flush=True)


def check_graph_fixtures():
    check_fixture_runner_controls()
    total=collect_fixture_shards(check_graph_fixture_shard)
    print("Finite scoped proof graph controls rejected",total,"malformed graphs",flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--proof-graph",type=Path)
    group.add_argument("--graph-fixtures",action="store_true")
    parser.add_argument("--proof-report",type=Path)
    args=parser.parse_args()
    if (args.proof_graph is None)!=(args.proof_report is None):
        parser.error("--proof-graph and --proof-report must be used together")
    if args.proof_graph is not None:
        check_graph(args.proof_graph,args.proof_report)
    else:
        check_graph_fixtures()
