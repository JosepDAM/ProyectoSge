# -*- coding: utf-8 -*-
{
    'name': "natacio",

    'summary': "Gestió de clubs, nadadors i campionats de natació",

    'description': """
Natació - mòdul per gestionar federats, clubs, campionats, sessions, proves i resultats.
    """,

    'author': "My Company",
    'website': "https://www.yourcompany.com",

    'category': 'Uncategorized',
    'version': '0.1',

    'depends': [
        'base',
        'contacts',
        'sale',
        'web',
        'website',
    ],

    'data': [
        'security/natacio_security.xml',
        'security/ir.model.access.csv',

        'views/menu.xml',
        'views/category_views.xml',
        'views/club_views.xml',
        'views/style_views.xml',
        'views/partner_swimmer_views.xml',
        'views/championship_views.xml',
        'views/session_views.xml',
        'views/event_views.xml',
        'views/views.xml',
        'views/templates.xml',
    ],

    'demo': [
        'demo/demo_swimmers.xml',
    ],

    'installable': True,
    'application': True,
}





