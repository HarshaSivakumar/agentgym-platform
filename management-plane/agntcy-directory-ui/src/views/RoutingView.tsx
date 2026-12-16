import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  Button,
  TextField,
  MenuItem,
  Alert,
  CircularProgress,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Chip,
  Tabs,
  Tab,
  IconButton,
  Tooltip,
  Divider,
} from '@mui/material';
import AltRouteIcon from '@mui/icons-material/AltRoute';
import SearchIcon from '@mui/icons-material/Search';
import DeleteIcon from '@mui/icons-material/Delete';
import RefreshIcon from '@mui/icons-material/Refresh';
import CloudSyncIcon from '@mui/icons-material/CloudSync';
import PublishIcon from '@mui/icons-material/Publish';
import {
  publishRouting,
  unpublishRouting,
  listRouting,
  searchRouting,
  createPublication,
  getPublication,
  listPublications,
  createFederationSync,
  getFederationSync,
  listFederationSyncs,
  deleteFederationSync,
} from '../api';

const ROUTING_QUERY_TYPES = [
  { value: 'RECORD_QUERY_TYPE_SKILL', label: 'Skill (e.g. text_completion)' },
  { value: 'RECORD_QUERY_TYPE_LOCATOR', label: 'Locator URL' },
  { value: 'RECORD_QUERY_TYPE_MODULE', label: 'Module ID / Name' },
  { value: 'RECORD_QUERY_TYPE_DOMAIN', label: 'Domain ID / Name' },
];

export const RoutingView: React.FC = () => {
  const [activeTab, setActiveTab] = useState(0);

  // Publish / Unpublish
  const [publishCids, setPublishCids] = useState('');
  const [pubLoading, setPubLoading] = useState(false);
  const [pubMessage, setPubMessage] = useState<string | null>(null);
  const [pubError, setPubError] = useState<string | null>(null);

  // List Routing Entries
  const [listQueryType, setListQueryType] = useState('RECORD_QUERY_TYPE_SKILL');
  const [listQueryValue, setListQueryValue] = useState('');
  const [listResults, setListResults] = useState<any[] | null>(null);
  const [listLoading, setListLoading] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  // Search Routing Layer
  const [searchQueryType, setSearchQueryType] = useState('RECORD_QUERY_TYPE_SKILL');
  const [searchQueryValue, setSearchQueryValue] = useState('');
  const [searchResults, setSearchResults] = useState<any[] | null>(null);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Publications State
  const [pubBatchCids, setPubBatchCids] = useState('');
  const [createdPubId, setCreatedPubId] = useState<string | null>(null);
  const [pubCreateLoading, setPubCreateLoading] = useState(false);
  const [pubCreateError, setPubCreateError] = useState<string | null>(null);

  const [lookupPubId, setLookupPubId] = useState('');
  const [pubDetails, setPubDetails] = useState<any | null>(null);
  const [pubLookupLoading, setPubLookupLoading] = useState(false);
  const [pubLookupError, setPubLookupError] = useState<string | null>(null);

  const [pubList, setPubList] = useState<any[] | null>(null);
  const [pubListLoading, setPubListLoading] = useState(false);

  // Federation Sync State
  const [remoteUrl, setRemoteUrl] = useState('grpc://remote.agntcy.net:8888');
  const [fedCids, setFedCids] = useState('');
  const [createdSyncId, setCreatedSyncId] = useState<string | null>(null);
  const [fedCreateLoading, setFedCreateLoading] = useState(false);
  const [fedCreateError, setFedCreateError] = useState<string | null>(null);

  const [lookupSyncId, setLookupSyncId] = useState('');
  const [lookupSyncResult, setLookupSyncResult] = useState<any | null>(null);
  const [lookupSyncLoading, setLookupSyncLoading] = useState(false);
  const [lookupSyncError, setLookupSyncError] = useState<string | null>(null);

  const [fedSyncList, setFedSyncList] = useState<any[] | null>(null);
  const [fedListLoading, setFedListLoading] = useState(false);

  // Publication Handlers
  const handleCreatePublication = async () => {
    if (!pubBatchCids.trim()) return;
    setPubCreateLoading(true);
    setPubCreateError(null);
    setCreatedPubId(null);
    try {
      const cids = pubBatchCids.split(',').map((c) => c.trim()).filter(Boolean);
      const res = await createPublication(cids);
      setCreatedPubId(res.publication_id);
      handleFetchPublications();
    } catch (e: any) {
      setPubCreateError(e.response?.data?.detail || e.message || 'Failed to create publication');
    } finally {
      setPubCreateLoading(false);
    }
  };

  const handleLookupPublication = async () => {
    if (!lookupPubId.trim()) return;
    setPubLookupLoading(true);
    setPubLookupError(null);
    setPubDetails(null);
    try {
      const res = await getPublication(lookupPubId.trim());
      setPubDetails(res.publication);
    } catch (e: any) {
      setPubLookupError(e.response?.data?.detail || e.message || 'Publication not found');
    } finally {
      setPubLookupLoading(false);
    }
  };

  const handleFetchPublications = async () => {
    setPubListLoading(true);
    try {
      const res = await listPublications(20, 0);
      setPubList(res.publications || []);
    } catch (e) {
      console.error(e);
    } finally {
      setPubListLoading(false);
    }
  };

  // Federation Sync Handlers
  const handleCreateFedSync = async () => {
    if (!remoteUrl.trim()) return;
    setFedCreateLoading(true);
    setFedCreateError(null);
    setCreatedSyncId(null);
    try {
      const cids = fedCids.split(',').map((c) => c.trim()).filter(Boolean);
      const res = await createFederationSync(remoteUrl.trim(), cids);
      setCreatedSyncId(res.sync_id);
      handleFetchFedSyncs();
    } catch (e: any) {
      setFedCreateError(e.response?.data?.detail || e.message || 'Failed to create federation sync');
    } finally {
      setFedCreateLoading(false);
    }
  };

  const handleFetchFedSyncs = async () => {
    setFedListLoading(true);
    try {
      const res = await listFederationSyncs(20, 0);
      setFedSyncList(res.syncs || []);
    } catch (e) {
      console.error(e);
    } finally {
      setFedListLoading(false);
    }
  };

  const handleDeleteFedSync = async (syncId: string) => {
    try {
      await deleteFederationSync(syncId);
      handleFetchFedSyncs();
    } catch (e) {
      console.error(e);
    }
  };

  const handleLookupFedSync = async () => {
    if (!lookupSyncId.trim()) return;
    setLookupSyncLoading(true);
    setLookupSyncError(null);
    setLookupSyncResult(null);
    try {
      const res = await getFederationSync(lookupSyncId.trim());
      setLookupSyncResult(res.sync || res);
    } catch (e: any) {
      setLookupSyncError(e?.response?.data?.detail || e.message || 'Federation sync job not found.');
    } finally {
      setLookupSyncLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === 1) handleFetchPublications();
    if (activeTab === 2) handleFetchFedSyncs();
  }, [activeTab]);

  const handlePublish = async () => {
    if (!publishCids.trim()) return;
    setPubLoading(true);
    setPubMessage(null);
    setPubError(null);
    try {
      const cids = publishCids.split(',').map((c) => c.trim()).filter(Boolean);
      await publishRouting(cids);
      setPubMessage(`Successfully published ${cids.length} CID(s) to the routing layer.`);
      setPublishCids('');
    } catch (e: any) {
      setPubError(e.response?.data?.detail || 'Failed to publish to routing.');
    } finally {
      setPubLoading(false);
    }
  };

  const handleUnpublish = async () => {
    if (!publishCids.trim()) return;
    setPubLoading(true);
    setPubMessage(null);
    setPubError(null);
    try {
      const cids = publishCids.split(',').map((c) => c.trim()).filter(Boolean);
      await unpublishRouting(cids);
      setPubMessage(`Successfully unpublished ${cids.length} CID(s) from routing.`);
      setPublishCids('');
    } catch (e: any) {
      setPubError(e.response?.data?.detail || 'Failed to unpublish.');
    } finally {
      setPubLoading(false);
    }
  };

  const handleList = async () => {
    setListLoading(true);
    setListError(null);
    try {
      const queries = listQueryValue.trim()
        ? [{ type: listQueryType, value: listQueryValue.trim() }]
        : [];
      const res = await listRouting(queries);
      setListResults(res.entries || []);
    } catch (e: any) {
      setListError(e.response?.data?.detail || 'Failed to list routing entries.');
    } finally {
      setListLoading(false);
    }
  };

  const handleSearchRouting = async () => {
    if (!searchQueryValue.trim()) return;
    setSearchLoading(true);
    setSearchError(null);
    try {
      const queries = [{ type: searchQueryType, value: searchQueryValue.trim() }];
      const res = await searchRouting(queries);
      setSearchResults(res.results || []);
    } catch (e: any) {
      setSearchError(e.response?.data?.detail || 'Routing search failed.');
    } finally {
      setSearchLoading(false);
    }
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Directory Routing & Federation
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Publish, discover, batch-publish, and federate agent records across multi-cloud directories.
        </Typography>
      </Box>

      <Tabs
        value={activeTab}
        onChange={(_, val) => setActiveTab(val)}
        sx={{ mb: 3, borderBottom: 1, borderColor: 'divider' }}
      >
        <Tab icon={<AltRouteIcon />} iconPosition="start" label="Routing Table & Search" />
        <Tab icon={<PublishIcon />} iconPosition="start" label="Batch Publications" />
        <Tab icon={<CloudSyncIcon />} iconPosition="start" label="Federation Sync" />
      </Tabs>

      {/* Tab 0: Routing Table & Search */}
      {activeTab === 0 && (
        <Grid container spacing={3} sx={{ mb: 3 }}>
          {/* Publish / Unpublish */}
          <Grid size={{ xs: 12 }}>
            <Card>
              <CardContent>
                <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
                  Publish / Unpublish CIDs
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Published CIDs become visible in the directory's routing mesh, allowing other agents to query and route tasks to them.
                </Typography>

                {pubMessage && <Alert severity="success" sx={{ mb: 2 }}>{pubMessage}</Alert>}
                {pubError && <Alert severity="error" sx={{ mb: 2 }}>{pubError}</Alert>}

                <TextField
                  fullWidth
                  size="small"
                  label="CID(s) — comma separated"
                  placeholder="bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
                  value={publishCids}
                  onChange={(e) => setPublishCids(e.target.value)}
                  sx={{ mb: 2 }}
                />

                <Box sx={{ display: 'flex', gap: 1.5 }}>
                  <Button
                    variant="contained"
                    startIcon={<AltRouteIcon />}
                    onClick={handlePublish}
                    disabled={pubLoading || !publishCids.trim()}
                  >
                    Publish to Routing
                  </Button>
                  <Button
                    variant="outlined"
                    color="warning"
                    onClick={handleUnpublish}
                    disabled={pubLoading || !publishCids.trim()}
                  >
                    Unpublish
                  </Button>
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* List Routing Entries */}
          <Grid size={{ xs: 12, md: 6 }}>
            <Card sx={{ height: '100%' }}>
              <CardContent>
                <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
                  List Routing Table
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Query entries in the routing table, optionally filtered by typed attributes.
                </Typography>

                {listError && <Alert severity="error" sx={{ mb: 2 }}>{listError}</Alert>}

                <Box sx={{ display: 'flex', gap: 1.5, mb: 2 }}>
                  <TextField
                    select
                    size="small"
                    label="Filter Type"
                    value={listQueryType}
                    onChange={(e) => setListQueryType(e.target.value)}
                    sx={{ width: '45%' }}
                  >
                    {ROUTING_QUERY_TYPES.map((t) => (
                      <MenuItem key={t.value} value={t.value}>
                        {t.label}
                      </MenuItem>
                    ))}
                  </TextField>
                  <TextField
                    fullWidth
                    size="small"
                    label="Value (optional)"
                    placeholder="e.g. text_completion"
                    value={listQueryValue}
                    onChange={(e) => setListQueryValue(e.target.value)}
                  />
                </Box>

                <Button
                  variant="contained"
                  onClick={handleList}
                  disabled={listLoading}
                  startIcon={listLoading ? <CircularProgress size={16} color="inherit" /> : <AltRouteIcon />}
                  sx={{ mb: 2 }}
                >
                  Fetch Routing Entries
                </Button>

                {listResults && (
                  <Box sx={{ maxHeight: 300, overflowY: 'auto' }}>
                    {listResults.length === 0 ? (
                      <Typography variant="body2" color="text.secondary">No matching routing entries.</Typography>
                    ) : (
                      <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)' }}>
                        <Table size="small">
                          <TableHead>
                            <TableRow>
                              <TableCell><strong>CID</strong></TableCell>
                              <TableCell><strong>Details</strong></TableCell>
                            </TableRow>
                          </TableHead>
                          <TableBody>
                            {listResults.map((item, idx) => (
                              <TableRow key={idx}>
                                <TableCell sx={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>
                                  {item.cid || item.record_ref?.cid || JSON.stringify(item)}
                                </TableCell>
                                <TableCell>
                                  <Chip label="Published" color="success" size="small" />
                                </TableCell>
                              </TableRow>
                            ))}
                          </TableBody>
                        </Table>
                      </TableContainer>
                    )}
                  </Box>
                )}
              </CardContent>
            </Card>
          </Grid>

          {/* Semantic Search Routing */}
          <Grid size={{ xs: 12, md: 6 }}>
            <Card sx={{ height: '100%' }}>
              <CardContent>
                <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
                  Search Routing Layer
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Perform semantic routing matching over agent skills, locators, and capabilities.
                </Typography>

                {searchError && <Alert severity="error" sx={{ mb: 2 }}>{searchError}</Alert>}

                <Box sx={{ display: 'flex', gap: 1.5, mb: 2 }}>
                  <TextField
                    select
                    size="small"
                    label="Query Type"
                    value={searchQueryType}
                    onChange={(e) => setSearchQueryType(e.target.value)}
                    sx={{ width: '45%' }}
                  >
                    {ROUTING_QUERY_TYPES.map((t) => (
                      <MenuItem key={t.value} value={t.value}>
                        {t.label}
                      </MenuItem>
                    ))}
                  </TextField>
                  <TextField
                    fullWidth
                    size="small"
                    label="Match Query"
                    placeholder="e.g. natural language processing"
                    value={searchQueryValue}
                    onChange={(e) => setSearchQueryValue(e.target.value)}
                  />
                </Box>

                <Button
                  variant="contained"
                  color="secondary"
                  onClick={handleSearchRouting}
                  disabled={searchLoading || !searchQueryValue.trim()}
                  startIcon={searchLoading ? <CircularProgress size={16} color="inherit" /> : <SearchIcon />}
                  sx={{ mb: 2 }}
                >
                  Search Routing Mesh
                </Button>

                {searchResults && (
                  <Box sx={{ maxHeight: 300, overflowY: 'auto' }}>
                    <pre style={{ margin: 0, fontSize: '0.85rem' }}>
                      {JSON.stringify(searchResults, null, 2)}
                    </pre>
                  </Box>
                )}
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}

      {/* Tab 1: Batch Publications */}
      {activeTab === 1 && (
        <Grid container spacing={3}>
          <Grid size={{ xs: 12, md: 6 }}>
            <Card>
              <CardContent>
                <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
                  Create Publication Batch
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Create an asynchronous publication batch for multiple agent record CIDs.
                </Typography>

                {createdPubId && <Alert severity="success" sx={{ mb: 2 }}>Created Publication ID: <code>{createdPubId}</code></Alert>}
                {pubCreateError && <Alert severity="error" sx={{ mb: 2 }}>{pubCreateError}</Alert>}

                <TextField
                  fullWidth
                  size="small"
                  label="Record CIDs (comma-separated)"
                  placeholder="bafybeig..., bafy2bza..."
                  value={pubBatchCids}
                  onChange={(e) => setPubBatchCids(e.target.value)}
                  sx={{ mb: 2 }}
                />

                <Button
                  variant="contained"
                  onClick={handleCreatePublication}
                  disabled={pubCreateLoading || !pubBatchCids.trim()}
                  startIcon={pubCreateLoading ? <CircularProgress size={16} color="inherit" /> : <PublishIcon />}
                >
                  Create Batch Publication
                </Button>
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12, md: 6 }}>
            <Card>
              <CardContent>
                <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
                  Lookup Publication Status
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Check state and metadata of a specific publication ID.
                </Typography>

                {pubLookupError && <Alert severity="error" sx={{ mb: 2 }}>{pubLookupError}</Alert>}

                <Box sx={{ display: 'flex', gap: 1.5, mb: 2 }}>
                  <TextField
                    fullWidth
                    size="small"
                    label="Publication ID"
                    placeholder="pub-..."
                    value={lookupPubId}
                    onChange={(e) => setLookupPubId(e.target.value)}
                  />
                  <Button
                    variant="outlined"
                    onClick={handleLookupPublication}
                    disabled={pubLookupLoading || !lookupPubId.trim()}
                  >
                    Lookup
                  </Button>
                </Box>

                {pubDetails && (
                  <Box sx={{ p: 1.5, bgcolor: 'background.default', borderRadius: 1 }}>
                    <pre style={{ margin: 0, fontSize: '0.8rem' }}>{JSON.stringify(pubDetails, null, 2)}</pre>
                  </Box>
                )}
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12 }}>
            <Card>
              <CardContent>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                    Recent Publications
                  </Typography>
                  <IconButton size="small" onClick={handleFetchPublications} disabled={pubListLoading}>
                    <RefreshIcon />
                  </IconButton>
                </Box>
                {pubList && pubList.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">No publications recorded yet.</Typography>
                ) : (
                  <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)' }}>
                    <Table size="small">
                      <TableHead>
                        <TableRow>
                          <TableCell><strong>Publication ID</strong></TableCell>
                          <TableCell><strong>Status</strong></TableCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {(pubList || []).map((p, idx) => (
                          <TableRow key={idx}>
                            <TableCell sx={{ fontFamily: 'monospace' }}>{p.publication_id || p.id || JSON.stringify(p)}</TableCell>
                            <TableCell><Chip label="Active" color="primary" size="small" /></TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </TableContainer>
                )}
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}

      {/* Tab 2: Federation Sync */}
      {activeTab === 2 && (
        <Grid container spacing={3}>
          <Grid size={{ xs: 12, md: 5 }}>
            <Card>
              <CardContent>
                <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
                  Initiate Federation Sync
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Federate and synchronize agent records between remote AGNTCY directory peers.
                </Typography>

                {createdSyncId && <Alert severity="success" sx={{ mb: 2 }}>Sync Job Created: <code>{createdSyncId}</code></Alert>}
                {fedCreateError && <Alert severity="error" sx={{ mb: 2 }}>{fedCreateError}</Alert>}

                <TextField
                  fullWidth
                  size="small"
                  label="Remote Directory Peer URL"
                  value={remoteUrl}
                  onChange={(e) => setRemoteUrl(e.target.value)}
                  sx={{ mb: 2 }}
                />

                <TextField
                  fullWidth
                  size="small"
                  label="Specific CIDs (comma-separated, optional)"
                  placeholder="bafy..."
                  value={fedCids}
                  onChange={(e) => setFedCids(e.target.value)}
                  sx={{ mb: 2 }}
                />

                <Button
                  variant="contained"
                  onClick={handleCreateFedSync}
                  disabled={fedCreateLoading || !remoteUrl.trim()}
                  startIcon={fedCreateLoading ? <CircularProgress size={16} color="inherit" /> : <CloudSyncIcon />}
                >
                  Create Federation Sync
                </Button>
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12, md: 7 }}>
            <Card>
              <CardContent>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                    Active Federation Sync Jobs
                  </Typography>
                  <IconButton size="small" onClick={handleFetchFedSyncs} disabled={fedListLoading}>
                    <RefreshIcon />
                  </IconButton>
                </Box>

                {fedSyncList && fedSyncList.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">No federation syncs configured yet.</Typography>
                ) : (
                  <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)' }}>
                    <Table size="small">
                      <TableHead>
                        <TableRow>
                          <TableCell><strong>Sync ID</strong></TableCell>
                          <TableCell><strong>Peer URL</strong></TableCell>
                          <TableCell><strong>Actions</strong></TableCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {(fedSyncList || []).map((s, idx) => (
                          <TableRow key={idx}>
                            <TableCell sx={{ fontFamily: 'monospace' }}>{s.sync_id || s.id}</TableCell>
                            <TableCell>{s.remote_directory_url || remoteUrl}</TableCell>
                            <TableCell>
                              <Tooltip title="Delete federation job">
                                <IconButton size="small" color="error" onClick={() => handleDeleteFedSync(s.sync_id || s.id)}>
                                  <DeleteIcon fontSize="small" />
                                </IconButton>
                              </Tooltip>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </TableContainer>
                )}

                <Divider sx={{ my: 3 }} />

                <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 700 }}>
                  Lookup Sync Job by ID
                </Typography>
                {lookupSyncError && <Alert severity="error" sx={{ mb: 2 }}>{lookupSyncError}</Alert>}
                <Box sx={{ display: 'flex', gap: 1.5, mb: 2 }}>
                  <TextField
                    fullWidth
                    size="small"
                    label="Federation Sync ID"
                    placeholder="sync_..."
                    value={lookupSyncId}
                    onChange={(e) => setLookupSyncId(e.target.value)}
                  />
                  <Button
                    variant="outlined"
                    onClick={handleLookupFedSync}
                    disabled={lookupSyncLoading || !lookupSyncId.trim()}
                    sx={{ flexShrink: 0 }}
                  >
                    {lookupSyncLoading ? 'Querying…' : 'Lookup Sync'}
                  </Button>
                </Box>
                {lookupSyncResult && (
                  <Box sx={{ p: 2, bgcolor: 'background.default', borderRadius: 1 }}>
                    <pre style={{ margin: 0, fontSize: '0.82rem', fontFamily: 'monospace' }}>
                      {JSON.stringify(lookupSyncResult, null, 2)}
                    </pre>
                  </Box>
                )}
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}
    </Box>
  );
};
