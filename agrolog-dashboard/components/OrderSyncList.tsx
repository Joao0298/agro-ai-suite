
import React, { useState, useMemo } from 'react';

type Order = {
    number: string;
    date: string;
    customer: string;
    value: string;
    region: string;
    crop: string;
    status: 'Pending' | 'In Progress' | 'Completed' | 'Cancelled';
};

const mockOrders: Order[] = [
    { number: 'ORD-20261107-004', date: '2026-11-06', customer: 'Grupo AgroSul', value: '$162,000.00', region: 'Bahia', crop: 'Café', status: 'Pending' },
    { number: 'ORD-20261107-005', date: '2026-11-06', customer: 'Grupo AgroSul', value: '$162,000.00', region: 'Bahia', crop: 'Café', status: 'Pending' },
    { number: 'ORD-20261105-002', date: '2026-11-04', customer: 'Cooperativa Verde Vale', value: '$89,000.00', region: 'Paraná', crop: 'Milho', status: 'In Progress' },
    { number: 'ORD-20261101-001', date: '2026-10-31', customer: 'Fazenda Boa Vista', value: '$125,000.00', region: 'Mato Grosso', crop: 'Soja', status: 'Completed' },
    { number: 'ORD-20261028-003', date: '2026-10-27', customer: 'Agropecuária Santa Luzia', value: '$54,000.00', region: 'Goiás', crop: 'Algodão', status: 'Completed' },
    { number: 'ORD-20261105-003', date: '2025-11-04', customer: 'Cooperativa Verde Vale', value: '$89,000.00', region: 'Paraná', crop: 'Milho', status: 'Cancelled' },
    { number: 'ORD-20261105-004', date: '2025-11-04', customer: 'Cooperativa Verde Vale', value: '$89,000.00', region: 'Paraná', crop: 'Milho', status: 'Completed' },
    { number: 'ORD-20261101-002', date: '2025-10-31', customer: 'Fazenda Boa Vista', value: '$125,000.00', region: 'Mato Grosso', crop: 'Soja', status: 'Completed' },
];

const getStatusClass = (status: string) => {
    switch(status) {
        case 'Pending': return 'bg-blue-500/10 text-blue-400';
        case 'In Progress': return 'bg-indigo-500/10 text-indigo-400';
        case 'Completed': return 'bg-green-500/10 text-green-400';
        case 'Cancelled': return 'bg-red-500/10 text-red-400';
        default: return 'bg-gray-500/10 text-gray-400';
    }
};

const StatusFilter: React.FC<{
    selectedStatus: string;
    setSelectedStatus: (status: string) => void;
}> = ({ selectedStatus, setSelectedStatus }) => {
    const [isOpen, setIsOpen] = useState(false);
    const statuses = ['All', 'Pending', 'In Progress', 'Completed', 'Cancelled'];

    return (
        <div className="relative">
            <button onClick={() => setIsOpen(!isOpen)} className="bg-card border border-border px-3 py-1.5 rounded-md text-sm font-medium flex items-center text-foreground">
                Order Status
                <svg xmlns="http://www.w3.org/2000/svg" className={`h-4 w-4 ml-1 text-muted-foreground transition-transform ${isOpen ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
            </button>
            {isOpen && (
                <div className="absolute mt-1 w-40 bg-popover border-border rounded-md shadow-lg z-10">
                    {statuses.map(status => (
                        <a href="#" key={status} onClick={(e) => { e.preventDefault(); setSelectedStatus(status); setIsOpen(false); }}
                           className={`block px-4 py-2 text-sm ${selectedStatus === status ? 'font-bold text-agrolog-blue' : 'text-popover-foreground'} hover:bg-accent`}>
                           {status}
                        </a>
                    ))}
                </div>
            )}
        </div>
    );
};


const SortableHeader: React.FC<{
    label: string;
    columnKey: keyof Order;
    sortConfig: { key: keyof Order | null, direction: 'ascending' | 'descending' };
    requestSort: (key: keyof Order) => void;
}> = ({ label, columnKey, sortConfig, requestSort }) => {
    const isSorted = sortConfig.key === columnKey;
    const icon = isSorted ? (sortConfig.direction === 'ascending' ? '▲' : '▼') : '';
    return (
        <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider cursor-pointer" onClick={() => requestSort(columnKey)}>
           <div className="flex items-center">
             <span>{label}</span>
             <span className="ml-1 text-primary">{icon}</span>
           </div>
        </th>
    );
};

const OrderSyncList: React.FC = () => {
    const [orders] = useState(mockOrders);
    const [statusFilter, setStatusFilter] = useState('All');
    type SortKeys = keyof Order;
    const [sortConfig, setSortConfig] = useState<{ key: SortKeys | null; direction: 'ascending' | 'descending' }>({ key: 'date', direction: 'descending' });

    const sortedAndFilteredOrders = useMemo(() => {
        let filtered = statusFilter === 'All' ? [...orders] : orders.filter(o => o.status === statusFilter);

        if (sortConfig.key) {
            filtered.sort((a, b) => {
                if (a[sortConfig.key!] < b[sortConfig.key!]) {
                    return sortConfig.direction === 'ascending' ? -1 : 1;
                }
                if (a[sortConfig.key!] > b[sortConfig.key!]) {
                    return sortConfig.direction === 'ascending' ? 1 : -1;
                }
                return 0;
            });
        }
        return filtered;
    }, [orders, statusFilter, sortConfig]);
    
    const requestSort = (key: SortKeys) => {
        let direction: 'ascending' | 'descending' = 'ascending';
        if (sortConfig.key === key && sortConfig.direction === 'ascending') {
            direction = 'descending';
        }
        setSortConfig({ key, direction });
    };

    return (
        <div className="p-6 h-full flex flex-col bg-background">
            <header className="pb-4">
                <div className="flex items-center justify-between">
                    <div>
                        <h1 className="text-2xl font-bold text-foreground">Order Sync List</h1>
                    </div>
                    <button className="bg-foreground text-background font-semibold py-2 px-4 rounded-md hover:opacity-90 transition-colors">
                        Add record
                    </button>
                </div>
                <div className="mt-4 flex items-center space-x-2">
                    <StatusFilter selectedStatus={statusFilter} setSelectedStatus={setStatusFilter} />
                    <button className="bg-card border border-border px-3 py-1.5 rounded-md text-sm font-medium flex items-center text-foreground">
                        Order Date
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 ml-1 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
                    </button>
                    <div className="flex-grow"/>
                    <button className="text-muted-foreground hover:text-foreground font-medium text-sm">Group</button>
                    <button className="text-muted-foreground hover:text-foreground font-medium text-sm">Filter</button>
                    <button className="text-muted-foreground hover:text-foreground font-medium text-sm">Sort</button>
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
                </div>
            </header>

            <div className="flex-1 overflow-x-auto border border-border bg-card rounded-lg">
                <table className="min-w-full divide-y divide-border">
                    <thead className="bg-muted/50">
                        <tr>
                           <SortableHeader label="Order Number" columnKey="number" sortConfig={sortConfig} requestSort={requestSort} />
                           <SortableHeader label="Order Date" columnKey="date" sortConfig={sortConfig} requestSort={requestSort} />
                           <SortableHeader label="Customer Name" columnKey="customer" sortConfig={sortConfig} requestSort={requestSort} />
                           <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">Order Value</th>
                           <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">Delivery Region</th>
                           <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">Crop Type</th>
                        </tr>
                    </thead>
                    <tbody className="bg-card divide-y divide-border">
                        {sortedAndFilteredOrders.map((order) => (
                            <tr key={order.number} className="hover:bg-muted/50">
                                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-foreground">
                                    <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${getStatusClass(order.status)}`}>{order.status}</span>
                                    <span className="ml-2">{order.number}</span>
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{new Date(order.date).toLocaleDateString()}</td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{order.customer}</td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{order.value}</td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{order.region}</td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{order.crop}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
                 <div className="p-4 text-sm text-muted-foreground hover:text-foreground cursor-pointer">
                    + Add record
                </div>
            </div>
        </div>
    );
};

export default OrderSyncList;
