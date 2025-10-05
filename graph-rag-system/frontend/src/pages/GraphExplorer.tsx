import React, { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Paper,
  Typography,
  TextField,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  Slider,
  Button,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Chip,
  Stack,
  IconButton,
  Tooltip,
  Card,
  CardContent,
  CircularProgress,
  Alert,
} from '@mui/material';
import {
  Search,
  FilterList,
  Edit,
  Refresh,
} from '@mui/icons-material';
import api from '../config/api';

interface GraphNode {
  id: string;
  label: string;
  type: string;
  properties: Record<string, any>;
  importance_score: number;
}

interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  weight: number;
  confidence: number;
  properties: Record<string, any>;
}

interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  stats: {
    total_nodes: number;
    total_edges: number;
  };
}

const nodeTypeColors: Record<string, string> = {
  document: '#1976d2',
  chunk: '#42a5f5',
  entity: '#66bb6a',
  concept: '#ffa726',
  topic: '#ef5350',
  unknown: '#9e9e9e',
};

const GraphExplorer: React.FC = () => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [nodeTypeFilter, setNodeTypeFilter] = useState<string>('all');
  const [minImportance, setMinImportance] = useState(0);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [editType, setEditType] = useState<'node' | 'edge'>('node');
  const [editData, setEditData] = useState<any>({});
  const [environments, setEnvironments] = useState<any[]>([]);
  const [selectedEnvironment, setSelectedEnvironment] = useState<string>('');

  // Fetch environments
  useEffect(() => {
    const fetchEnvironments = async () => {
      try {
        const response = await api.get('/api/v1/environments/');
        setEnvironments(response.data);
        if (response.data.length > 0) {
          setSelectedEnvironment(response.data[0].id);
        }
      } catch (err) {
        console.error('Failed to fetch environments:', err);
      }
    };
    fetchEnvironments();
  }, []);

  // Fetch graph data
  const fetchGraphData = async () => {
    if (!selectedEnvironment) return;

    setLoading(true);
    setError(null);
    try {
      const response = await api.get(`/api/v1/graph/explorer/${selectedEnvironment}`);
      setGraphData(response.data);
    } catch (err) {
      setError('Failed to load graph data. Make sure you have processed documents in this environment.');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchGraphData();
  }, [selectedEnvironment]);

  // Filter nodes based on search and filters
  const filteredData = React.useMemo(() => {
    if (!graphData) return { nodes: [], edges: [] };

    const filteredNodes = graphData.nodes.filter((node) => {
      const matchesSearch = node.label.toLowerCase().includes(searchTerm.toLowerCase());
      const matchesType = nodeTypeFilter === 'all' || node.type === nodeTypeFilter;
      const matchesImportance = node.importance_score >= minImportance;
      return matchesSearch && matchesType && matchesImportance;
    });

    const nodeIds = new Set(filteredNodes.map((n) => n.id));
    const filteredEdges = graphData.edges.filter(
      (edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target)
    );

    return { nodes: filteredNodes, edges: filteredEdges };
  }, [graphData, searchTerm, nodeTypeFilter, minImportance]);

  const handleNodeClick = (node: GraphNode) => {
    setSelectedNode(node);
    setSelectedEdge(null);
  };

  const handleEditNode = () => {
    if (!selectedNode) return;
    setEditType('node');
    setEditData({
      label: selectedNode.label,
      importance_score: selectedNode.importance_score,
      properties: selectedNode.properties,
    });
    setEditDialogOpen(true);
  };

  const handleEditEdge = () => {
    if (!selectedEdge) return;
    setEditType('edge');
    setEditData({
      weight: selectedEdge.weight,
      confidence: selectedEdge.confidence,
      properties: selectedEdge.properties,
    });
    setEditDialogOpen(true);
  };

  const handleSaveEdit = async () => {
    try {
      if (editType === 'node' && selectedNode) {
        await api.put(`/api/v1/graph/nodes/${selectedNode.id}`, editData);
        // Update local state
        setGraphData((prev) => {
          if (!prev) return null;
          return {
            ...prev,
            nodes: prev.nodes.map((n) =>
              n.id === selectedNode.id ? { ...n, ...editData } : n
            ),
          };
        });
        setSelectedNode({ ...selectedNode, ...editData });
      } else if (editType === 'edge' && selectedEdge) {
        await api.put(`/api/v1/graph/edges/${selectedEdge.id}`, editData);
        // Update local state
        setGraphData((prev) => {
          if (!prev) return null;
          return {
            ...prev,
            edges: prev.edges.map((e) =>
              e.id === selectedEdge.id ? { ...e, ...editData } : e
            ),
          };
        });
        setSelectedEdge({ ...selectedEdge, ...editData });
      }
      setEditDialogOpen(false);
    } catch (err) {
      console.error('Failed to save edit:', err);
    }
  };

  const nodeTypes = React.useMemo(() => {
    if (!graphData) return [];
    return Array.from(new Set(graphData.nodes.map((n) => n.type)));
  }, [graphData]);

  const getConnectedNodes = (nodeId: string) => {
    if (!graphData) return [];
    const connectedIds = new Set<string>();
    
    graphData.edges.forEach(edge => {
      if (edge.source === nodeId) connectedIds.add(edge.target);
      if (edge.target === nodeId) connectedIds.add(edge.source);
    });
    
    return graphData.nodes.filter(node => connectedIds.has(node.id));
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="70vh">
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Box p={3}>
        <Alert severity="error">{error}</Alert>
        <Typography variant="body2" sx={{ mt: 2 }}>
          Selected Environment ID: {selectedEnvironment || 'None'}
        </Typography>
      </Box>
    );
  }

  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Graph Explorer
      </Typography>

      {/* Controls */}
      <Paper sx={{ p: 2, mb: 2 }}>
        <Stack direction="row" spacing={2} alignItems="center">
          <FormControl size="small" sx={{ minWidth: 200 }}>
            <InputLabel>Environment</InputLabel>
            <Select
              value={selectedEnvironment}
              onChange={(e) => setSelectedEnvironment(e.target.value)}
              label="Environment"
            >
              {environments.map((env) => (
                <MenuItem key={env.id} value={env.id}>
                  {env.name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <TextField
            size="small"
            placeholder="Search nodes..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            InputProps={{
              startAdornment: <Search sx={{ mr: 1, color: 'action.active' }} />,
            }}
            sx={{ minWidth: 250 }}
          />

          <FormControl size="small" sx={{ minWidth: 150 }}>
            <InputLabel>Node Type</InputLabel>
            <Select
              value={nodeTypeFilter}
              onChange={(e) => setNodeTypeFilter(e.target.value)}
              label="Node Type"
            >
              <MenuItem value="all">All Types</MenuItem>
              {nodeTypes.map((type) => (
                <MenuItem key={type} value={type}>
                  {type}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <Box sx={{ minWidth: 200 }}>
            <Typography variant="caption">Min Importance: {minImportance}</Typography>
            <Slider
              value={minImportance}
              onChange={(e, value) => setMinImportance(value as number)}
              min={0}
              max={10}
              step={0.5}
              size="small"
            />
          </Box>

          <Box sx={{ flexGrow: 1 }} />

          <Tooltip title="Refresh">
            <IconButton onClick={fetchGraphData} size="small">
              <Refresh />
            </IconButton>
          </Tooltip>
        </Stack>
      </Paper>

      {/* Graph Statistics */}
      {graphData && (
        <Paper sx={{ p: 2, mb: 2 }}>
          <Stack direction="row" spacing={4}>
            <Typography variant="body2">
              <strong>Total Nodes:</strong> {graphData.stats.total_nodes}
            </Typography>
            <Typography variant="body2">
              <strong>Total Edges:</strong> {graphData.stats.total_edges}
            </Typography>
            <Typography variant="body2">
              <strong>Filtered Nodes:</strong> {filteredData.nodes.length}
            </Typography>
            <Typography variant="body2">
              <strong>Filtered Edges:</strong> {filteredData.edges.length}
            </Typography>
          </Stack>
        </Paper>
      )}
      
      {graphData && graphData.stats.total_nodes === 0 && (
        <Alert severity="info" sx={{ mb: 2 }}>
          No data found in this environment. Please upload and process some documents first.
        </Alert>
      )}

      <Box display="flex" gap={2}>
        {/* Node List */}
        <Paper sx={{ width: 400, p: 2, height: '70vh', overflowY: 'auto' }}>
          <Typography variant="h6" gutterBottom>
            Nodes ({filteredData.nodes.length})
          </Typography>
          <Stack spacing={1}>
            {filteredData.nodes.map((node) => (
              <Card
                key={node.id}
                sx={{
                  cursor: 'pointer',
                  bgcolor: selectedNode?.id === node.id ? 'action.selected' : 'background.paper',
                  '&:hover': { bgcolor: 'action.hover' },
                }}
                onClick={() => handleNodeClick(node)}
              >
                <CardContent sx={{ py: 1 }}>
                  <Stack direction="row" alignItems="center" justifyContent="space-between">
                    <Box>
                      <Typography variant="body2" fontWeight="bold">
                        {node.label}
                      </Typography>
                      <Stack direction="row" spacing={1} alignItems="center">
                        <Chip
                          label={node.type}
                          size="small"
                          sx={{
                            backgroundColor: nodeTypeColors[node.type] || nodeTypeColors.unknown,
                            color: 'white',
                            fontSize: '0.7rem',
                          }}
                        />
                        <Typography variant="caption" color="text.secondary">
                          Score: {node.importance_score.toFixed(1)}
                        </Typography>
                      </Stack>
                    </Box>
                  </Stack>
                </CardContent>
              </Card>
            ))}
          </Stack>
        </Paper>

        {/* Details Panel */}
        <Paper sx={{ flex: 1, p: 2, height: '70vh', overflowY: 'auto' }}>
          {selectedNode ? (
            <Box>
              <Stack direction="row" justifyContent="space-between" alignItems="center" mb={2}>
                <Typography variant="h6">Node Details</Typography>
                <IconButton onClick={handleEditNode} size="small">
                  <Edit />
                </IconButton>
              </Stack>
              
              <Stack spacing={2}>
                <Box>
                  <Typography variant="body2" color="text.secondary">ID</Typography>
                  <Typography variant="body1">{selectedNode.id}</Typography>
                </Box>
                
                <Box>
                  <Typography variant="body2" color="text.secondary">Label</Typography>
                  <Typography variant="body1">{selectedNode.label}</Typography>
                </Box>
                
                <Box>
                  <Typography variant="body2" color="text.secondary">Type</Typography>
                  <Chip
                    label={selectedNode.type}
                    size="small"
                    sx={{
                      backgroundColor: nodeTypeColors[selectedNode.type],
                      color: 'white',
                    }}
                  />
                </Box>
                
                <Box>
                  <Typography variant="body2" color="text.secondary">Importance Score</Typography>
                  <Typography variant="body1">{selectedNode.importance_score}</Typography>
                </Box>
                
                {Object.keys(selectedNode.properties).length > 0 && (
                  <Box>
                    <Typography variant="body2" color="text.secondary" gutterBottom>Properties</Typography>
                    {Object.entries(selectedNode.properties).map(([key, value]) => (
                      <Typography key={key} variant="body2" sx={{ ml: 2 }}>
                        <strong>{key}:</strong> {JSON.stringify(value)}
                      </Typography>
                    ))}
                  </Box>
                )}
                
                <Box>
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    Connected Nodes ({getConnectedNodes(selectedNode.id).length})
                  </Typography>
                  <Stack spacing={1}>
                    {getConnectedNodes(selectedNode.id).map((node) => (
                      <Card
                        key={node.id}
                        sx={{
                          cursor: 'pointer',
                          bgcolor: 'background.default',
                          '&:hover': { bgcolor: 'action.hover' },
                        }}
                        onClick={() => handleNodeClick(node)}
                      >
                        <CardContent sx={{ py: 1 }}>
                          <Typography variant="body2">{node.label}</Typography>
                          <Chip
                            label={node.type}
                            size="small"
                            sx={{
                              backgroundColor: nodeTypeColors[node.type],
                              color: 'white',
                              fontSize: '0.6rem',
                            }}
                          />
                        </CardContent>
                      </Card>
                    ))}
                  </Stack>
                </Box>
              </Stack>
            </Box>
          ) : (
            <Box display="flex" alignItems="center" justifyContent="center" height="100%">
              <Typography color="text.secondary">
                Select a node to view details
              </Typography>
            </Box>
          )}
        </Paper>
      </Box>

      {/* Edit Dialog */}
      <Dialog open={editDialogOpen} onClose={() => setEditDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>
          Edit {editType === 'node' ? 'Node' : 'Edge'}
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} mt={2}>
            {editType === 'node' && (
              <>
                <TextField
                  label="Label"
                  value={editData.label || ''}
                  onChange={(e) => setEditData({ ...editData, label: e.target.value })}
                  fullWidth
                />
                <TextField
                  label="Importance Score"
                  type="number"
                  value={editData.importance_score || 0}
                  onChange={(e) =>
                    setEditData({ ...editData, importance_score: parseFloat(e.target.value) })
                  }
                  fullWidth
                  inputProps={{ min: 0, max: 10, step: 0.1 }}
                />
              </>
            )}
            {editType === 'edge' && (
              <>
                <TextField
                  label="Weight"
                  type="number"
                  value={editData.weight || 0}
                  onChange={(e) =>
                    setEditData({ ...editData, weight: parseFloat(e.target.value) })
                  }
                  fullWidth
                  inputProps={{ min: 0, step: 0.1 }}
                />
                <TextField
                  label="Confidence"
                  type="number"
                  value={editData.confidence || 0}
                  onChange={(e) =>
                    setEditData({ ...editData, confidence: parseFloat(e.target.value) })
                  }
                  fullWidth
                  inputProps={{ min: 0, max: 1, step: 0.1 }}
                />
              </>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditDialogOpen(false)}>Cancel</Button>
          <Button onClick={handleSaveEdit} variant="contained">
            Save
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default GraphExplorer;