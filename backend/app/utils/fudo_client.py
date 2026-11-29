import requests
import os
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Any


class FudoClient:
    """Client for interacting with Fudo API"""
    
    AUTH_URL = "https://auth.fu.do/api"
    BASE_URL = "https://api.fu.do/v1alpha1"

    EXPENSE_FIELDS = ('date', 'dueDate', 'amount', 'description', 'status', 'canceled', 'receiptNumber',
                      'useInCashCount')
    EXPENSE_RELATIONS = ('provider', 'expenseCategory', 'paymentMethod', 'receiptType', 'cashRegister')
    
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None,
                 timeout: Optional[float] = None):
        self.api_key = api_key or os.getenv('FUDO_API_KEY')
        self.timeout = timeout  # segundos por pedido; None = sin límite (como siempre)
        self.api_secret = api_secret or os.getenv('FUDO_API_SECRET')
        self.token = None
        self.token_expiration = None
        
        if not self.api_key or not self.api_secret:
            raise ValueError("FUDO_API_KEY and FUDO_API_SECRET must be set in environment variables")
    
    def _authenticate(self) -> str:
        """Authenticate with Fudo API and get access token"""
        payload = {
            "apiKey": self.api_key,
            "apiSecret": self.api_secret
        }
        
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json"
        }
        
        try:
            response = requests.post(self.AUTH_URL, json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            
            data = response.json()
            self.token = data.get('token')
            exp_timestamp = data.get('exp')
            
            if exp_timestamp:
                self.token_expiration = datetime.fromtimestamp(exp_timestamp)
            else:
                self.token_expiration = datetime.now() + timedelta(hours=23)
            
            return self.token
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Error authenticating with Fudo API: {str(e)}")
    
    def _get_valid_token(self) -> str:
        """Get a valid token, refreshing if necessary"""
        if not self.token or not self.token_expiration:
            return self._authenticate()
        
        if datetime.now() >= self.token_expiration - timedelta(minutes=5):
            return self._authenticate()
        
        return self.token
    
    def _make_request(self, endpoint: str, params: Optional[Dict] = None) -> Dict:
        """Make authenticated request to Fudo API"""
        token = self._get_valid_token()
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }
        
        url = f"{self.BASE_URL}{endpoint}"
        
        try:
            response = requests.get(url, headers=headers, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
            
        except requests.exceptions.RequestException as e:
            detail = e.response.text[:500] if e.response is not None else ''
            raise Exception(f"Error making request to Fudo API: {str(e)} {detail}".strip())
    
    def get_sales(self, 
                  page_size: int = 500, 
                  page_number: int = 1,
                  filters: Optional[Dict] = None,
                  extra_params: Optional[Dict] = None) -> Dict:
        """
        Get sales from Fudo API
        
        Args:
            page_size: Number of items per page (max 500)
            page_number: Page number to retrieve
            filters: Optional filters (e.g., {'closedAt': 'and(gte.2024-01-01T00:00:00Z,lte.2024-01-31T23:59:59Z)'})
        
        Returns:
            Dictionary with sales data
        """
        params = {
            'page[size]': min(page_size, 500),
            'page[number]': page_number
        }
        
        if filters:
            for key, value in filters.items():
                params[f'filter[{key}]'] = value
        if extra_params:
            params.update(extra_params)
        
        return self._make_request('/sales', params)
    
    def get_all_sales(self, 
                      start_date: Optional[str] = None,
                      end_date: Optional[str] = None) -> List[Dict]:
        """
        Get all sales from Fudo API with pagination
        
        Args:
            start_date: Start date in ISO format (e.g., '2024-01-01T00:00:00Z')
            end_date: End date in ISO format (e.g., '2024-01-31T23:59:59Z')
        
        Returns:
            List of all sales
        """
        all_sales = []
        page_number = 1
        page_size = 500
        
        # Use API date filters if provided
        filters = {}
        if start_date and end_date:
            # Format: and(gte.2024-01-01T00:00:00Z,lte.2024-01-31T23:59:59Z)
            filters['createdAt'] = f'and(gte.{start_date},lte.{end_date})'
        elif start_date:
            # Format: gte.2024-01-01T00:00:00Z
            filters['createdAt'] = f'gte.{start_date}'
        elif end_date:
            # Format: lte.2024-01-31T23:59:59Z
            filters['createdAt'] = f'lte.{end_date}'
        
        # Only fetch closed sales
        filters['saleState'] = 'in.(CLOSED)'
        
        while True:
            response = self.get_sales(page_size=page_size, page_number=page_number, filters=filters)
            sales_data = response.get('data', [])
            
            if not sales_data:
                break
            
            all_sales.extend(sales_data)
            
            if len(sales_data) < page_size:
                break
            
            page_number += 1
        
        return all_sales
    
    def get_all_sales_with_included(self,
                                    start_date: Optional[str] = None,
                                    end_date: Optional[str] = None,
                                    states=('CLOSED',)) -> Dict:
        """Ventas (por defecto cerradas) con sus ítems, productos, mozo, mesa, caja y pagos (`included` deduplicado)."""
        from app.services.sale_fudo_parsing import request_params

        filters = {'saleState': f"in.({','.join(states)})"}
        if start_date and end_date:
            filters['createdAt'] = f'and(gte.{start_date},lte.{end_date})'
        elif start_date:
            filters['createdAt'] = f'gte.{start_date}'
        elif end_date:
            filters['createdAt'] = f'lte.{end_date}'

        all_sales, included = [], {}
        page_number, page_size = 1, 500
        while True:
            response = self.get_sales(page_size=page_size, page_number=page_number, filters=filters,
                                      extra_params=request_params())
            data = response.get('data', []) or []
            all_sales.extend(data)
            for item in response.get('included', []) or []:
                included.setdefault((item.get('type'), str(item.get('id'))), item)
            if len(data) < page_size:
                break
            page_number += 1
        return {'data': all_sales, 'included': list(included.values())}

    def first_sale_date(self):
        """Fecha (Argentina) de la venta más antigua de Fudo, o None si no hay ventas."""
        from app.utils.timezone_utils import convert_utc_to_argentina

        response = self.get_sales(page_size=1, page_number=1,
                                  extra_params={'sort': 'createdAt', 'fields[sale]': 'createdAt'})
        data = response.get('data') or []
        created = ((data[0].get('attributes') or {}).get('createdAt')) if data else None
        if not created:
            return None
        moment = datetime.fromisoformat(str(created).replace('Z', '+00:00'))
        return convert_utc_to_argentina(moment).date()

    def get_expenses(self,
                     page_size: int = 500, 
                     page_number: int = 1,
                     filters: Optional[Dict] = None) -> Dict:
        """
        Get expenses from Fudo API
        
        Args:
            page_size: Number of items per page (max 500)
            page_number: Page number to retrieve
            filters: Optional filters (e.g., {'date': 'and(gte.2024-01-01,lte.2024-01-31)'})
        
        Returns:
            Dictionary with expenses data
        """
        params = {
            'page[size]': min(page_size, 500),
            'page[number]': page_number,
            'include': ','.join(self.EXPENSE_RELATIONS),
            # Sin fields[...] Fudo devuelve los gastos sin atributos (ver openapi v1alpha1, listExpenses).
            'fields[expense]': ','.join(self.EXPENSE_FIELDS + self.EXPENSE_RELATIONS),
            **{f'fields[{relation}]': 'name' for relation in self.EXPENSE_RELATIONS},
        }
        
        if filters:
            for key, value in filters.items():
                params[f'filter[{key}]'] = value
        
        return self._make_request('/expenses', params)
    
    def get_all_expenses_with_included(self,
                                       start_date: Optional[str] = None,
                                       end_date: Optional[str] = None) -> Dict[str, List[Dict]]:
        """
        Get all expenses with their JSON:API `included` resources (provider, category, payment method...).

        Args:
            start_date: Start date in format YYYY-MM-DD
            end_date: End date in format YYYY-MM-DD

        Returns:
            {'data': [...expenses], 'included': [...related resources, deduplicated by (type, id)]}
        """
        filters = {}
        if start_date and end_date:
            filters['date'] = f'and(gte.{start_date},lte.{end_date})'
        elif start_date:
            filters['date'] = f'gte.{start_date}'
        elif end_date:
            filters['date'] = f'lte.{end_date}'

        all_expenses = []
        included = {}
        page_number = 1
        page_size = 500
        while True:
            response = self.get_expenses(page_size=page_size, page_number=page_number, filters=filters)
            expenses_data = response.get('data', [])
            for item in response.get('included', []) or []:
                included.setdefault((item.get('type'), str(item.get('id'))), item)
            if not expenses_data:
                break
            all_expenses.extend(expenses_data)
            if len(expenses_data) < page_size:
                break
            page_number += 1

        return {'data': all_expenses, 'included': list(included.values())}

    def get_all_expenses(self,
                         start_date: Optional[str] = None,
                         end_date: Optional[str] = None) -> List[Dict]:
        """Get all expenses (without included resources)."""
        return self.get_all_expenses_with_included(start_date=start_date, end_date=end_date)['data']

    def get_expense_categories(self, page_size: int = 500, page_number: int = 1) -> Dict:
        """Get expense categories from Fudo API"""
        params = {
            'page[size]': min(page_size, 500),
            'page[number]': page_number,
            'fields[expenseCategory]': 'active,financialCategory,name,parentCategory'
        }
        return self._make_request('/expense-categories', params)
    
    def get_payment_methods(self, page_size: int = 500, page_number: int = 1) -> Dict:
        """Get payment methods from Fudo API"""
        params = {
            'page[size]': min(page_size, 500),
            'page[number]': page_number
        }
        return self._make_request('/payment-methods', params)

    def get_products(self, page_size: int = 500, page_number: int = 1) -> Dict:
        """Get a page of products from Fudo API"""
        params = {'page[size]': min(page_size, 500), 'page[number]': page_number}
        return self._make_request('/products', params)

    def get_product_categories(self, page_size: int = 500, page_number: int = 1) -> Dict:
        """Get a page of product categories from Fudo API"""
        params = {'page[size]': min(page_size, 500), 'page[number]': page_number}
        return self._make_request('/product-categories', params)

    def get_all_products(self) -> List[Dict]:
        """Get all products (active and inactive), following pagination"""
        return self._get_all_pages(self.get_products)

    def get_all_product_categories(self) -> List[Dict]:
        """Get all product categories, following pagination"""
        return self._get_all_pages(self.get_product_categories)

    def _get_all_pages(self, fetch_page, page_size: int = 500) -> List[Dict]:
        items = []
        page_number = 1
        while True:
            data = fetch_page(page_size=page_size, page_number=page_number).get('data', [])
            items.extend(data)
            if len(data) < page_size:
                return items
            page_number += 1
