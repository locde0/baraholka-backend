from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('lots', '0002_rename_photos_url_lot_photos'),
    ]

    operations = [
        migrations.AddField(
            model_name='lot',
            name='title',
            field=models.CharField(default='', max_length=120),
            preserve_default=False,
        ),
    ]
