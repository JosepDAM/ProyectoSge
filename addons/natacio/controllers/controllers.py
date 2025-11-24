# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request

class NatacioAPI(http.Controller):

    @http.route('/natacio/api/championship/<int:champ_id>/results', type='json', auth='user', methods=['GET'])
    def championship_results(self, champ_id, **kwargs):
        champ = request.env['natacio.championship'].sudo().browse(champ_id)
        if not champ.exists():
            return {'error': 'Campionat no trobat', 'championship_id': champ_id}
        results = []
        # recorrer tots els events del campionat
        events = request.env['natacio.event'].sudo().search([('championship_id', '=', champ.id)])
        for ev in events:
            for r in ev.global_results_ids.sudo():
                results.append({
                    'event': ev.name,
                    'swimmer': r.swimmer_id.name if r.swimmer_id else False,
                    'club': r.swimmer_id.club_id.name if r.swimmer_id and r.swimmer_id.club_id else False,
                    'time_seconds': r.time_seconds,
                    'position': r.position,
                })
        return {
            'championship': champ.name,
            'id': champ.id,
            'results': results
        }
