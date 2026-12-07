from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("batik_custom", "0017_load_catalog"),
    ]

    operations = [
        migrations.AddField(
            model_name="batikorder",
            name="voucher_code",
            field=models.CharField(blank=True, max_length=60),
        ),
        migrations.AddField(
            model_name="batikorder",
            name="discount_percent",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AlterField(
            model_name="batikorder",
            name="payment_method",
            field=models.CharField(
                choices=[
                    ("bank", "Transfer Bank"),
                    ("ewallet", "E-Wallet"),
                    ("va", "Virtual Account"),
                    ("qris", "QRIS"),
                    ("card", "Kartu Debit / Kredit"),
                    ("cod", "COD (Bayar di Tempat)"),
                ],
                max_length=20,
            ),
        ),
    ]
