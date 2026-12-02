// Hood box blend mockups (12/1/2026): the cooktop wall at night with every light on, from the owner's screenshot angle and two closer.
night(true);
await settle();
await view('main', 16, 46.8, 5.6, 90, 6);
await view('close', 8.5, 47.0, 5.4, 90, 10);
await view('side', 7, 43, 5.4, 128, 6);
return { expo: EXPO };
