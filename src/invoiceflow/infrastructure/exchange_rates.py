from decimal import Decimal

from invoiceflow.domain.entities import money
from invoiceflow.domain.enums import Currency


class FixedExchangeRateProvider:
    """Deterministic demo rates; replace this adapter with a live provider in production."""

    mdl_per_unit = {
        Currency.MDL: Decimal("1"),
        Currency.EUR: Decimal("19.50"),
        Currency.USD: Decimal("17.30"),
    }

    def convert(self, amount: Decimal, source: Currency, target: Currency) -> Decimal:
        amount_in_mdl = Decimal(amount) * self.mdl_per_unit[source]
        return money(amount_in_mdl / self.mdl_per_unit[target])

