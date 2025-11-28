# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from datetime import timedelta
import random
import math

# ------------------------------------------------------------------
# Categoria (rangs d'edat)
# ------------------------------------------------------------------
class NatacioCategory(models.Model):
    _name = 'natacio.category'
    _description = "Categoria (rangs d'edat)"

    name = fields.Char(string='Nom', required=True)
    age_min = fields.Integer(string='Edat mínima', required=True)
    age_max = fields.Integer(string='Edat màxima', required=True)

    _sql_constraints = [
        ('age_min_lt_max', 'CHECK (age_min <= age_max)', "L'edat mínima ha de ser menor o igual que l'edat màxima.")
    ]

    @api.constrains('age_min', 'age_max')
    def _check_no_overlap(self):
        for rec in self:
            others = self.search([('id', '!=', rec.id)])
            for o in others:
                if not (rec.age_max < o.age_min or rec.age_min > o.age_max):
                    raise ValidationError(_('Les categories no poden tenir rangs d\'edat solapats: %s i %s') % (rec.name, o.name))


# ------------------------------------------------------------------
# Club
# ------------------------------------------------------------------
class NatacioClub(models.Model):
    _name = 'natacio.club'
    _description = 'Club de natació'

    name = fields.Char(string='Nom', required=True)
    town = fields.Char(string='Poble')
    logo = fields.Binary(string='Logo')
    members_count = fields.Integer(string='Socis', default=0)
    swimmer_ids = fields.One2many('natacio.swimmer', 'partner_id', string='Nadadors')  # delegació: partner_id al swimmer
    championship_ids = fields.Many2many('natacio.championship', string='Campionats inscrits')
    ranking_points = fields.Float(string='Punts (cache)', compute='_compute_ranking_points', store=True)

    @api.depends('swimmer_ids.results_ids.position')
    def _compute_ranking_points(self):
        for club in self:
            pts = 0.0
            for sw in club.swimmer_ids:
                for r in sw.results_ids:
                    if r.position and r.position > 0:
                        pts += max(0, 10.0 / r.position)
            club.ranking_points = pts


# ------------------------------------------------------------------
# Estil
# ------------------------------------------------------------------
class NatacioStyle(models.Model):
    _name = 'natacio.style'
    _description = 'Estil de natació'

    name = fields.Char(string='Nom', required=True)
    # relacion many2many amb swimmers (taula pròpia)
    top_swimmers = fields.Many2many('natacio.swimmer', string='Millors nadadors (cache)')


# ------------------------------------------------------------------
# Nadador - delegació sobre res.partner (ús de _inherits)
# ------------------------------------------------------------------
class NatacioSwimmer(models.Model):
    _name = 'natacio.swimmer'
    _description = 'Nadador federat (delegació sobre res.partner)'
    # Deleguem els camps de res.partner: els camps de partner (name, email, phone...)
    # estaran accessibles des de natacio.swimmer a través del partner_id
    _inherits = {'res.partner': 'partner_id'}

    partner_id = fields.Many2one('res.partner', string='Partner relacional', required=True, ondelete='cascade', help='Partner delegat: emmagatzema nom, contacte, etc.')
    # aquest camp diferencia els partners normals dels nadadors (usarem això per filtrar)
    is_swimmer = fields.Boolean(string='És nadador', default=True)

    # Camps específics de natació (s'esmagatzemen a la taula natacio_swimmer)
    birth_year = fields.Integer(string='Any de naixement')
    age = fields.Integer(string='Edat', compute='_compute_age', store=True)
    category_id = fields.Many2one('natacio.category', string='Categoria')
    # club_id apunta al club; a NatacioClub hem fet swimmer_ids One2many amb partner_id
    club_id = fields.Many2one('natacio.club', string='Club')
    styles_ids = fields.Many2many('natacio.style', string='Estils')
    best_times_ids = fields.One2many('natacio.best.time', 'swimmer_id', string='Millors temps')
    results_ids = fields.One2many('natacio.result', 'swimmer_id', string='Resultats')

    # Quota / pagaments
    last_payment_date = fields.Date(string='Últim pagament')
    membership_valid_until = fields.Date(string='Quota vàlida fins', compute='_compute_membership_valid_until', store=True)
    membership_progress = fields.Float(string='Percentatge quota', compute='_compute_membership_progress')
    membership_product_id = fields.Many2one('product.product', string='Producte quota')

    @api.depends('birth_year')
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.birth_year:
                rec.age = today.year - int(rec.birth_year)
            else:
                rec.age = 0

    @api.depends('last_payment_date')
    def _compute_membership_valid_until(self):
        for rec in self:
            if rec.last_payment_date:
                rec.membership_valid_until = fields.Date.to_string(fields.Date.from_string(rec.last_payment_date) + timedelta(days=365))
            else:
                rec.membership_valid_until = False

    @api.depends('last_payment_date')
    def _compute_membership_progress(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.last_payment_date:
                start = fields.Date.from_string(rec.last_payment_date)
                end = start + timedelta(days=365)
                total = (end - start).days
                left = (end - fields.Date.from_string(today)).days
                if total > 0:
                    prog = (1 - (left / total)) * 100.0
                    rec.membership_progress = max(0.0, min(100.0, prog))
                else:
                    rec.membership_progress = 100.0
            else:
                rec.membership_progress = 0.0

    def action_register_payment(self):
        """
        Botó per registrar pagament presencial:
        - crea una comanda de venda (sale.order) amb el producte de quota si existeix.
        - actualitza last_payment_date a avui.
        Nota: si no tens el mòdul 'sale' instal·lat, aquesta acció només actualitza la data.
        """
        # agafar models de forma segura
        SaleModel = self.env['sale.order'] if 'sale.order' in self.env else None
        ProductModel = self.env['product.product'] if 'product.product' in self.env else None

        today = fields.Date.context_today(self)
        for rec in self:
            product = rec.membership_product_id
            if not product and ProductModel:
                product = ProductModel.search([('type', '=', 'service')], limit=1)
            if not product:
                raise ValidationError(_('No existeix un producte per a la quota. Configura membership_product_id.'))
            if not SaleModel:
                rec.last_payment_date = today
                continue
            so = SaleModel.create({
                'partner_id': rec.partner_id.id,
                'order_line': [(0, 0, {
                    'product_id': product.id,
                    'product_uom_qty': 1,
                    'price_unit': product.list_price,
                })]
            })
            try:
                so.action_confirm()
            except Exception:
                pass
            rec.last_payment_date = today


# ------------------------------------------------------------------
# Millor temps (cache)
# ------------------------------------------------------------------
class NatacioBestTime(models.Model):
    _name = 'natacio.best.time'
    _description = 'Millor temps d\'un nadador per estil'

    swimmer_id = fields.Many2one('natacio.swimmer', string='Nadador', required=True, ondelete='cascade')
    style_id = fields.Many2one('natacio.style', string='Estil', required=True)
    time_seconds = fields.Float(string='Temps (s)')
    championship_id = fields.Many2one('natacio.championship', string='Campionat')


# ------------------------------------------------------------------
# Campionat
# ------------------------------------------------------------------
class NatacioChampionship(models.Model):
    _name = 'natacio.championship'
    _description = 'Campionat de natació'

    name = fields.Char(string='Nom', required=True)
    club_ids = fields.Many2many('natacio.club', string='Clubs inscrits')
    swimmer_ids = fields.Many2many('natacio.swimmer', string='Nadadors inscrits')
    session_ids = fields.One2many('natacio.session', 'championship_id', string='Sessions')
    date_start = fields.Date(string='Data inici')
    date_end = fields.Date(string='Data final')
    ranking_cache = fields.Text(string='Classificació (cache)')

    def action_populate_demo(self, clubs=None, swimmers_per_club=10):
        Club = self.env['natacio.club']
        Swimmer = self.env['natacio.swimmer']
        Category = self.env['natacio.category']
        Style = self.env['natacio.style']
        if not self.date_start:
            self.date_start = fields.Date.context_today(self)
        if not self.date_end:
            self.date_end = fields.Date.to_string(fields.Date.from_string(self.date_start) + timedelta(days=1))
        clubs_rec = Club.search([], limit=20) if not clubs else Club.browse(clubs)
        if clubs_rec:
            self.club_ids = [(6, 0, clubs_rec.ids)]
        swimmers_added = []
        for c in clubs_rec:
            # busquem swimmers relacionats a cada club (els swimmers delegats tenen partner_id que apunta a res.partner)
            sws = Swimmer.search([('club_id', '=', c.id)], limit=swimmers_per_club)
            swimmers_added += sws.ids
        if swimmers_added:
            self.swimmer_ids = [(6, 0, swimmers_added)]
        start = fields.Date.from_string(self.date_start)
        for i in range(3):
            d = start + timedelta(days=i)
            self.env['natacio.session'].create({
                'name': '%s - Sessió %d' % (self.name, i+1),
                'date': fields.Date.to_string(d),
                'championship_id': self.id,
            })
        cat_ids = Category.search([]).ids
        style_ids = Style.search([]).ids
        for cat in cat_ids:
            for st in style_ids:
                self.env['natacio.event'].create({
                    'name': '%s - %s - %s' % (self.name, Category.browse(cat).name, Style.browse(st).name),
                    'championship_id': self.id,
                    'style_id': st,
                    'category_id': cat,
                })
        return True

    def action_generate_series(self, max_per_series=8):
        Event = self.env['natacio.event']
        Series = self.env['natacio.series']
        for ev in Event.search([('championship_id', '=', self.id)]):
            candidates = self.swimmer_ids.filtered(lambda s: s.category_id == ev.category_id)
            candidates = candidates.filtered(lambda s: (not s.membership_valid_until) or (fields.Date.from_string(s.membership_valid_until) >= fields.Date.context_today(self)))
            ev.inscribed_ids = [(6, 0, candidates.ids)]
            count = len(candidates)
            num_series = math.ceil(count / max_per_series) if count > 0 else 0
            ev.series_ids.unlink()
            for sidx in range(1, int(num_series) + 1):
                Series.create({
                    'event_id': ev.id,
                    'name': '%s - Sèrie %s' % (ev.name, sidx),
                    'sequence': sidx,
                })
        return True

    def action_calculate_results(self):
        Event = self.env['natacio.event']
        for ev in Event.search([('championship_id', '=', self.id)]):
            ev.generate_results()
        self._compute_ranking()
        return True

    def _compute_ranking(self):
        Result = self.env['natacio.result']
        results = Result.search([('event_id.championship_id', '=', self.id)])
        ranking = {}
        for r in results:
            key = (r.event_id.category_id.id if r.event_id.category_id else 0,
                   r.event_id.style_id.id if r.event_id.style_id else 0)
            ranking.setdefault(key, []).append({
                'swimmer': r.swimmer_id.partner_id.name if r.swimmer_id and r.swimmer_id.partner_id else (r.swimmer_id.name if r.swimmer_id else ''),
                'time': r.time_seconds,
                'club': r.swimmer_id.club_id.name if r.swimmer_id and r.swimmer_id.club_id else False,
            })
        for k in ranking:
            ranking[k] = sorted(ranking[k], key=lambda x: x['time'])
        self.ranking_cache = str(ranking)


# ------------------------------------------------------------------
# Sessió
# ------------------------------------------------------------------
class NatacioSession(models.Model):
    _name = 'natacio.session'
    _description = 'Sessió del campionat'

    name = fields.Char(string='Nom', required=True)
    date = fields.Date(string='Data', required=True)
    start_datetime = fields.Datetime(string='Inici')
    end_datetime = fields.Datetime(string='Fi', compute='_compute_end_datetime', store=True)
    championship_id = fields.Many2one('natacio.championship', string='Campionat')
    event_ids = fields.One2many('natacio.event', 'session_id', string='Proves')
    duration_minutes = fields.Integer(string='Duració (min)', compute='_compute_duration', store=True)

    @api.depends('event_ids.series_ids')
    def _compute_duration(self):
        for rec in self:
            total_series = sum(len(e.series_ids) for e in rec.event_ids)
            rec.duration_minutes = total_series * 10

    @api.depends('start_datetime', 'duration_minutes')
    def _compute_end_datetime(self):
        for rec in self:
            if rec.start_datetime and rec.duration_minutes:
                sd = fields.Datetime.from_string(rec.start_datetime)
                rec.end_datetime = fields.Datetime.to_string(sd + timedelta(minutes=rec.duration_minutes))
            else:
                rec.end_datetime = rec.start_datetime

    @api.constrains('start_datetime')
    def _check_no_overlap(self):
        for rec in self:
            if not rec.start_datetime or not rec.end_datetime:
                continue
            others = self.search([
                ('id', '!=', rec.id),
                ('championship_id', '=', rec.championship_id.id),
                ('start_datetime', '!=', False)
            ])
            sd = fields.Datetime.from_string(rec.start_datetime)
            ed = fields.Datetime.from_string(rec.end_datetime)
            for o in others:
                osd = fields.Datetime.from_string(o.start_datetime)
                oed = fields.Datetime.from_string(o.end_datetime) if o.end_datetime else osd + timedelta(minutes=o.duration_minutes or 0)
                if sd < oed and osd < ed:
                    raise ValidationError(_('La sessió solapa amb %s') % o.name)


# ------------------------------------------------------------------
# Prova (Event)
# ------------------------------------------------------------------
class NatacioEvent(models.Model):
    _name = 'natacio.event'
    _description = 'Prova / event'

    name = fields.Char(string='Nom', required=True)
    championship_id = fields.Many2one('natacio.championship', string='Campionat')
    session_id = fields.Many2one('natacio.session', string='Sessió')
    style_id = fields.Many2one('natacio.style', string='Estil')
    category_id = fields.Many2one('natacio.category', string='Categoria')
    inscribed_ids = fields.Many2many('natacio.swimmer', string='Inscrits')
    series_ids = fields.One2many('natacio.series', 'event_id', string='Sèries')
    global_results_ids = fields.One2many('natacio.result', 'event_id', string='Resultats globals')

    def generate_results(self):
        max_per_series = 8
        swimmers = self.inscribed_ids
        if not swimmers:
            return
        if not self.series_ids:
            num_series = math.ceil(len(swimmers) / max_per_series)
            for i in range(1, int(num_series) + 1):
                self.env['natacio.series'].create({
                    'event_id': self.id,
                    'name': '%s - Sèrie %d' % (self.name, i),
                    'sequence': i,
                })
        series_list = self.series_ids.sorted(key='sequence')
        i = 0
        for sw in swimmers:
            target = series_list[i % len(series_list)]
            if sw.id not in target.swimmer_ids.ids:
                target.write({'swimmer_ids': [(4, sw.id)]})
            i += 1
        for s in series_list:
            s.generate_series_results()


# ------------------------------------------------------------------
# Sèries
# ------------------------------------------------------------------
class NatacioSeries(models.Model):
    _name = 'natacio.series'
    _description = "Sèries d'una prova"

    name = fields.Char(string='Nom', required=True)
    event_id = fields.Many2one('natacio.event', string='Prova', ondelete='cascade')
    sequence = fields.Integer(string='Seq', default=1)
    swimmer_ids = fields.Many2many('natacio.swimmer', string='Nadadors')
    result_ids = fields.One2many('natacio.result', 'series_id', string='Resultats')

    def generate_series_results(self):
        base_mean = 60.0
        style_adj = 0.0
        if self.event_id and self.event_id.style_id:
            style_adj = 0.0
        cat_adj = 0.0
        if self.event_id and self.event_id.category_id:
            cat_adj = max(0, (self.event_id.category_id.age_min - 10) * 0.2)
        mean = base_mean + style_adj + cat_adj
        sd = max(1.0, mean * 0.05)
        results_created = []
        for sw in self.swimmer_ids:
            t = random.gauss(mean, sd)
            t = max(0.1, float(t))
            res = self.env['natacio.result'].create({
                'series_id': self.id,
                'event_id': self.event_id.id,
                'swimmer_id': sw.id,
                'time_seconds': round(t, 2),
                'raw_generated': True,
            })
            results_created.append(res)
        sorted_r = sorted(results_created, key=lambda r: r.time_seconds)
        for idx, r in enumerate(sorted_r, start=1):
            r.position = idx


# ------------------------------------------------------------------
# Resultat
# ------------------------------------------------------------------
class NatacioResult(models.Model):
    _name = 'natacio.result'
    _description = 'Resultat d\'un nadador en sèrie/prova'

    series_id = fields.Many2one('natacio.series', string='Sèrie')
    event_id = fields.Many2one('natacio.event', string='Prova')
    swimmer_id = fields.Many2one('natacio.swimmer', string='Nadador')
    time_seconds = fields.Float(string='Temps (s)', required=True)
    position = fields.Integer(string='Posició')
    notes = fields.Text(string='Observacions')
    raw_generated = fields.Boolean(string='Generat (demo)', default=False)

    _sql_constraints = [
        ('time_positive', 'CHECK (time_seconds >= 0)', 'El temps ha de ser positiu')
    ]

    @api.model
    def create(self, vals):
        rec = super(NatacioResult, self).create(vals)
        try:
            if rec.swimmer_id and rec.event_id and rec.event_id.style_id:
                bt = self.env['natacio.best.time'].search([
                    ('swimmer_id', '=', rec.swimmer_id.id),
                    ('style_id', '=', rec.event_id.style_id.id)
                ], limit=1)
                if not bt or rec.time_seconds < bt.time_seconds:
                    if bt:
                        bt.time_seconds = rec.time_seconds
                        bt.championship_id = rec.event_id.championship_id.id
                    else:
                        self.env['natacio.best.time'].create({
                            'swimmer_id': rec.swimmer_id.id,
                            'style_id': rec.event_id.style_id.id,
                            'time_seconds': rec.time_seconds,
                            'championship_id': rec.event_id.championship_id.id,
                        })
        except Exception:
            pass
        return rec
