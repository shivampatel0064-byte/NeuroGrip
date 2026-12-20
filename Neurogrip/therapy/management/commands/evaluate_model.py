"""Check the RehabFlex model against the demo CSV: python manage.py evaluate_model"""
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand, CommandError

from therapy import ml
from therapy.models import REVIEW_LABEL as REVIEW


class Command(BaseCommand):
    help = "Evaluate the RehabFlex model on data/rehabflex_demo_data.csv."

    def handle(self, *args, **opts):
        try:
            model = ml.get_model()
        except ml.ModelUnavailable as exc:
            raise CommandError(str(exc))
        rows = ml.read_demo_csv()
        raw_ok = rules_ok = 0
        per_class = defaultdict(lambda: [0, 0])
        overrides = Counter()
        raw_results = ml.raw_predict_many(model, [f for f, _ in rows])
        for (feats, truth), (raw, _probs) in zip(rows, raw_results):
            final = REVIEW if ml.safety_reasons(feats) else raw
            raw_ok += raw == truth
            rules_ok += final == truth
            per_class[truth][1] += 1
            per_class[truth][0] += final == truth
            if final != raw:
                overrides[(raw, final)] += 1
        n = len(rows)
        self.stdout.write(f"Records: {n}")
        self.stdout.write(f"Model alone:            {raw_ok / n:.1%}")
        self.stdout.write(f"Model + safety rules:   {rules_ok / n:.1%}")
        self.stdout.write("Per class (with safety rules):")
        for label, (ok, total) in sorted(per_class.items()):
            self.stdout.write(f"  {label:32s} {ok}/{total}  {ok / total:.0%}")
        self.stdout.write(f"Safety rules changed the model's answer on {sum(overrides.values())} records.")
        self.stdout.write(self.style.WARNING(
            "Note: this CSV is synthetic and the model has probably seen it during training, "
            "so these numbers are optimistic. Not clinical validation."
        ))
