def renderer(mode):
    library, _, cache = mode.partition(":")
    if library == "disnake":
        import disnake as sdk
        from disnake.webhook.async_ import handle_message_parameters as pack
    else:
        import discord as sdk
        from discord.webhook.async_ import handle_message_parameters as pack

    if cache:
        import dc_lang as dc
        from dc_lang.discord import Adapter

        adapter = Adapter(library)
        compile_source = {"hot": dc.compile, "cold": dc.Program}[cache]

        def render(level, source, data):
            payload = compile_source(source).render("Card", data)
            return pack(
                previous_allowed_mentions=None, **adapter._message(payload)
            ).payload

        return render

    if library == "disnake":

        def serialize(items):
            return pack(previous_allowed_mentions=None, components=items).payload
    elif library == "discord.py":

        def serialize(items):
            view = sdk.ui.LayoutView()
            for item in items:
                view.add_item(item)
            return pack(previous_allowed_mentions=None, view=view).payload
    else:

        def serialize(items):
            return pack(
                previous_allowed_mentions=None, view=sdk.ui.DesignerView(*items)
            ).payload

    ui = sdk.ui

    def native(level, source, data):
        if level == 4:
            items = []
            for team in data["teams"]:
                children = [ui.TextDisplay("## " + team["name"])]
                if team["is_vip"]:
                    children.append(ui.TextDisplay("💎 Premium"))
                children.extend(ui.TextDisplay("• " + p) for p in team["players"])
                children.append(
                    ui.MediaGallery(
                        *(sdk.MediaGalleryItem(url) for url in team["images"])
                    )
                )
                items.append(ui.Container(*children))
        elif level == 3:
            section = ui.Section(
                ui.TextDisplay("Маршрут для " + data["name"]),
                accessory=ui.Thumbnail(data["icon"]),
            )
            menu = ui.Select(
                custom_id="route",
                options=[
                    sdk.SelectOption(label="Лес", value="forest"),
                    sdk.SelectOption(label="Горы", value="hills"),
                ],
            )
            items = [ui.Container(section, ui.ActionRow(menu))]
        else:
            items = [ui.TextDisplay(f"Привет, {data['name']}!")]
            if level == 2:
                items.append(
                    ui.ActionRow(
                        ui.Button(
                            label="Играть",
                            custom_id="play",
                            style=sdk.ButtonStyle.primary,
                        ),
                        ui.Button(
                            label="Правила",
                            custom_id="rules",
                            style=sdk.ButtonStyle.secondary,
                        ),
                    )
                )
        return serialize(items)

    return native
