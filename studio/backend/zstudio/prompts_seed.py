"""Built-in example prompts (English, as the model's text encoder works best with it). Seeded once."""
from __future__ import annotations

CATEGORIES = ["cinematic", "photoreal", "product", "advertising", "fashion", "food", "architecture", "portrait",
              "landscape", "automotive", "social", "render3d", "illustration"]

BUILTIN = [
    ("cinematic", "Rain-soaked neon alley",
     "A cinematic film still of a lone detective in a long coat walking through a rain-soaked neon alley in Istanbul at night, "
     "reflections of red and teal signs on wet cobblestones, light fog, anamorphic 40mm lens, shallow depth of field, "
     "subtle film grain, moody high-contrast lighting, 2.39:1 composition."),
    ("cinematic", "Desert convoy at dawn",
     "Wide cinematic shot of a convoy of old off-road trucks crossing vast golden sand dunes at dawn, long shadows, dust "
     "trails glowing in backlight, epic scale, shot on 35mm film, warm color grade, crisp horizon, atmospheric haze."),
    ("photoreal", "Fisherman at the Bosphorus",
     "A realistic photograph of an elderly fisherman mending his net on a wooden boat at the Bosphorus in early morning light, "
     "weathered hands, knitted cap, seagulls in the background, Galata tower in soft haze, 85mm lens, natural colors, fine detail."),
    ("photoreal", "Morning market stall",
     "A documentary-style photograph of a busy morning street market with crates of fresh tomatoes, peppers and herbs, "
     "a vendor smiling behind the stall, soft overcast daylight, 35mm lens, natural skin tones, realistic textures."),
    ("product", "Perfume bottle on stone",
     "Studio product photograph of a minimalist glass perfume bottle standing on a slab of dark wet slate, a single drop "
     "of water on the glass, soft rim light, black background, crisp reflections, macro lens, commercial quality, high detail."),
    ("product", "Wireless headphones floating",
     "Premium product shot of matte white wireless over-ear headphones floating at a slight angle above a pastel beige "
     "surface, soft shadow below, diffused studio lighting, clean minimal composition, sharp focus, catalog photography."),
    ("advertising", "Iced coffee splash",
     "High-end advertising photograph of a tall glass of iced coffee with milk swirling in, ice cubes and a dynamic "
     "splash frozen in mid-air, coffee beans scattered around, warm backlight, deep brown and cream palette, sharp detail."),
    ("advertising", "Running shoe hero shot",
     "Bold sportswear advertisement of a neon orange running shoe mid-stride above a cracked asphalt track, dust particles "
     "flying, dramatic low angle, hard side light, dark background, energetic and powerful mood, ultra sharp."),
    ("fashion", "Editorial on a rooftop",
     "Fashion editorial photograph of a model in an oversized camel wool coat standing on a city rooftop at golden hour, "
     "wind in her hair, skyline softly blurred behind, 85mm lens, elegant pose, warm natural light, magazine quality."),
    ("fashion", "Monochrome studio look",
     "Black-and-white studio fashion portrait of a model in a sculptural white dress against a seamless grey backdrop, "
     "strong single softbox from the side, graceful pose, high contrast, crisp fabric texture, timeless editorial style."),
    ("food", "Turkish breakfast spread",
     "Overhead food photograph of a traditional Turkish breakfast spread on a rustic wooden table: simit, olives, cheeses, "
     "honey with kaymak, tomatoes, cucumbers and tulip glasses of tea, soft window light, appetizing natural colors."),
    ("food", "Steaming ramen bowl",
     "Close-up food photograph of a steaming bowl of ramen with a soft-boiled egg, sliced chashu, green onions and nori, "
     "chopsticks lifting noodles, dark moody background, side light making the steam visible, shallow depth of field."),
    ("architecture", "Brutalist museum",
     "Architectural photograph of a brutalist concrete museum with dramatic geometric forms under a clear blue sky, "
     "sharp shadows, a few small people for scale, symmetrical composition, tilt-shift lens, clean lines, high detail."),
    ("architecture", "Scandinavian interior",
     "Interior design photograph of a bright Scandinavian living room with oak floors, a linen sofa, large windows "
     "overlooking a pine forest, soft daylight, minimal decor, calm neutral palette, wide-angle lens, realistic materials."),
    ("portrait", "Natural light portrait",
     "Close-up portrait of a young woman with freckles by a window, soft natural light on her face, gentle smile, "
     "green eyes in sharp focus, blurred warm background, 85mm f/1.8, realistic skin texture, calm and honest mood."),
    ("portrait", "Craftsman in workshop",
     "Environmental portrait of a middle-aged woodworker in his workshop holding a hand plane, sawdust in the air lit by "
     "a shaft of sunlight, tools on the wall behind him, warm tones, 50mm lens, documentary style, rich detail."),
    ("landscape", "Cappadocia balloons",
     "Breathtaking landscape photograph of dozens of hot air balloons rising over the fairy chimneys of Cappadocia at "
     "sunrise, soft pink and gold sky, layered valleys, morning mist, wide-angle lens, vivid but natural colors."),
    ("landscape", "Alpine lake reflection",
     "Serene landscape photograph of a crystal-clear alpine lake perfectly reflecting snow-capped peaks, a small wooden "
     "boat at the shore, pine trees, calm early morning light, polarizing filter, ultra sharp from foreground to horizon."),
    ("automotive", "Sports car coastal road",
     "Ultra realistic cinematic photograph of a luxury sports car on a coastal road in Izmir at sunset, dramatic lighting, "
     "realistic reflections on the paint, motion-blurred road, premium automotive advertising photography."),
    ("automotive", "Classic car in the rain",
     "Moody automotive photograph of a vintage dark green coupe parked on a cobblestone street in the rain at night, "
     "glowing street lamps, water droplets on the polished body, reflections on wet stones, 50mm lens, cinematic grade."),
    ("social", "Cozy coffee flat lay",
     "Instagram-style flat lay of a latte with heart latte art, an open notebook, a croissant and dried flowers on a "
     "cream linen tablecloth, soft morning light, warm pastel tones, clean composition with space for text."),
    ("social", "Travel selfie spot",
     "Bright lifestyle photograph of a traveler in a straw hat looking at the sea from a white-washed terrace in a Greek "
     "island village, blue domes in the background, sunny day, vibrant but natural colors, vertical social media framing."),
    ("render3d", "Isometric tiny room",
     "Isometric 3D render of a cozy tiny gamer room with a desk, glowing monitor, plants and a cat sleeping on a bean bag, "
     "soft global illumination, pastel colors, clay-like materials, octane-style render, clean background."),
    ("render3d", "Abstract glass shapes",
     "Abstract 3D render of translucent iridescent glass spheres and torus shapes floating over a soft gradient-free "
     "white floor, caustic light patterns, studio lighting, high-end CGI, physically based materials, minimal composition."),
    ("illustration", "Storybook forest",
     "Whimsical children's book illustration of a small fox carrying a lantern through an enchanted forest at dusk, "
     "glowing mushrooms, fireflies, soft watercolor textures, warm and magical atmosphere, gentle muted palette."),
    ("illustration", "Retro travel poster",
     "Vintage travel poster illustration of the Galata Tower and the Golden Horn at sunset, flat shapes, limited warm "
     "color palette, subtle paper grain, bold simple composition, mid-century graphic design style, no text."),
]
